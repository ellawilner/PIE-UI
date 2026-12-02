#include <math.h>
#include <stdlib.h>
#include <ctype.h>
#include <string.h>
#include <Servo.h>

const uint8_t STEP_PINS[2] = {2, 3};
const uint8_t DIRECTION_PINS[2] = {5, 6};
const uint8_t ENABLE_PIN = 8;
const uint8_t PEN_SERVO_PIN = 11;

const float STEPS_PER_MM[2] = {40.0f, 48.0f};
const float MAX_TRAVEL_MM[2] = {200.0f, 300.0f};
const float ACCELERATION_MM_SEC2[2] = {40.0f, 40.0f};
const float MAX_FEED_MM_MIN = 500.0f;
const float MIN_FEED_MM_MIN = 10.0f;
const uint8_t STEP_PULSE_US = 10;
const int PEN_UP_ANGLE = 90;
const int PEN_DOWN_ANGLE = 110;
const uint16_t PEN_SETTLE_MS = 400;

long positionSteps[2] = {0, 0};
bool absoluteMode = true;
float unitScale = 1.0f;
float feedRateMmMin = 500.0f;
int motionMode = 1;
bool penIsDown = false;
Servo penServo;

char inputLine[100];
uint8_t inputLength = 0;
bool inputOverflow = false;

struct ParsedLine {
  bool hasAxis[3];
  float axisValueMm[3];
  bool hasFeedRate;
  float feedRateMmMin;
  bool hasMotionMode;
  int motionMode;
  bool absoluteMode;
  float unitScale;
};

void reportError(const char *message) {
  Serial.print(F("error: "));
  Serial.println(message);
}

bool parseLine(char *line, ParsedLine &parsed, bool &hasCommand) {
  memset(&parsed, 0, sizeof(parsed));
  parsed.absoluteMode = absoluteMode;
  parsed.unitScale = unitScale;
  parsed.motionMode = motionMode;
  parsed.feedRateMmMin = feedRateMmMin;
  hasCommand = false;

  bool inParentheses = false;
  char *write = line;
  for (char *read = line; *read; ++read) {
    if (*read == '(') {
      inParentheses = true;
    } else if (*read == ')') {
      inParentheses = false;
    } else if (*read == ';' && !inParentheses) {
      break;
    } else if (!inParentheses) {
      *write++ = *read;
    }
  }
  *write = '\0';

  char *cursor = line;
  while (*cursor) {
    while (isspace(*cursor)) {
      ++cursor;
    }
    if (!*cursor) {
      break;
    }

    char letter = toupper(*cursor++);
    char *end = NULL;
    double value = strtod(cursor, &end);
    if (end == cursor || !isfinite(value)) {
      return false;
    }
    cursor = end;
    hasCommand = true;

    switch (letter) {
      case 'N':
        break;
      case 'G': {
        int code = (int)lround(value);
        if (fabs(value - code) > 0.0001f) {
          return false;
        }
        if (code == 0 || code == 1) {
          parsed.hasMotionMode = true;
          parsed.motionMode = code;
        } else if (code == 20 || code == 21) {
          parsed.unitScale = code == 20 ? 25.4f : 1.0f;
        } else if (code == 90 || code == 91) {
          parsed.absoluteMode = code == 90;
        } else {
          return false;
        }
        break;
      }
      case 'M': {
        int code = (int)lround(value);
        if (fabs(value - code) > 0.0001f || (code != 2 && code != 30)) {
          return false;
        }
        break;
      }
      case 'X':
        parsed.hasAxis[0] = true;
        parsed.axisValueMm[0] = (float)value * parsed.unitScale;
        break;
      case 'Y':
        parsed.hasAxis[1] = true;
        parsed.axisValueMm[1] = (float)value * parsed.unitScale;
        break;
      case 'Z':
        parsed.hasAxis[2] = true;
        parsed.axisValueMm[2] = (float)value * parsed.unitScale;
        break;
      case 'F':
        parsed.hasFeedRate = true;
        parsed.feedRateMmMin = (float)value * parsed.unitScale;
        break;
      default:
        return false;
    }
  }
  return true;
}

bool moveTo(const long targetSteps[2], float feedMmMin, bool rapid) {
  long deltaSteps[2];
  unsigned long axisSteps[2];
  unsigned long masterSteps = 0;
  double distanceSquared = 0.0;
  double pathAcceleration = INFINITY;

  for (uint8_t axis = 0; axis < 2; ++axis) {
    float targetMm = targetSteps[axis] / STEPS_PER_MM[axis];
    if (targetMm < -0.001f || targetMm > MAX_TRAVEL_MM[axis] + 0.001f) {
      reportError("target exceeds configured travel");
      return false;
    }
    deltaSteps[axis] = targetSteps[axis] - positionSteps[axis];
    axisSteps[axis] = labs(deltaSteps[axis]);
    if (axisSteps[axis] > masterSteps) {
      masterSteps = axisSteps[axis];
    }
    float deltaMm = deltaSteps[axis] / STEPS_PER_MM[axis];
    distanceSquared += (double)deltaMm * deltaMm;
  }

  if (masterSteps == 0) {
    return true;
  }

  double pathLengthMm = sqrt(distanceSquared);
  for (uint8_t axis = 0; axis < 2; ++axis) {
    float deltaMm = fabs((float)deltaSteps[axis] / STEPS_PER_MM[axis]);
    if (deltaMm > 0.0f) {
      double axisLimitedAcceleration =
          ACCELERATION_MM_SEC2[axis] * pathLengthMm / deltaMm;
      if (axisLimitedAcceleration < pathAcceleration) {
        pathAcceleration = axisLimitedAcceleration;
      }
    }
  }

  float selectedFeed = rapid ? MAX_FEED_MM_MIN : feedMmMin;
  double maxSpeedMmSec = selectedFeed / 60.0;
  double distancePerStepMm = pathLengthMm / masterSteps;

  digitalWrite(ENABLE_PIN, LOW);
  for (uint8_t axis = 0; axis < 2; ++axis) {
    digitalWrite(DIRECTION_PINS[axis], deltaSteps[axis] >= 0 ? HIGH : LOW);
  }
  delayMicroseconds(5);

  unsigned long accumulator[2] = {0, 0};
  uint32_t nextStepAt = micros();
  uint32_t lastBusyAt = millis();

  for (unsigned long step = 0; step < masterSteps; ++step) {
    double midpointMm = distancePerStepMm * (step + 0.5);
    double remainingMm = pathLengthMm - midpointMm;
    double rampDistanceMm = midpointMm < remainingMm ? midpointMm : remainingMm;
    double speedSquared = 2.0 * pathAcceleration * rampDistanceMm;
    double maxSpeedSquared = maxSpeedMmSec * maxSpeedMmSec;
    if (speedSquared > maxSpeedSquared) {
      speedSquared = maxSpeedSquared;
    }
    double stepInterval = distancePerStepMm / sqrt(speedSquared) * 1000000.0;
    uint32_t stepIntervalUs = (uint32_t)stepInterval;
    if (stepIntervalUs == 0) {
      stepIntervalUs = 1;
    }

    while ((int32_t)(micros() - nextStepAt) < 0) {
      if ((uint32_t)(millis() - lastBusyAt) >= 1000) {
        Serial.println(F("busy"));
        lastBusyAt = millis();
      }
    }

    for (uint8_t axis = 0; axis < 2; ++axis) {
      accumulator[axis] += axisSteps[axis];
      if (accumulator[axis] >= masterSteps) {
        digitalWrite(STEP_PINS[axis], HIGH);
        accumulator[axis] -= masterSteps;
      }
    }

    delayMicroseconds(STEP_PULSE_US);
    for (uint8_t axis = 0; axis < 2; ++axis) {
      digitalWrite(STEP_PINS[axis], LOW);
    }
    nextStepAt += stepIntervalUs;
  }

  for (uint8_t axis = 0; axis < 2; ++axis) {
    positionSteps[axis] = targetSteps[axis];
  }
  return true;
}

void setPenState(bool down) {
  if (down == penIsDown) {
    return;
  }
  penServo.write(down ? PEN_DOWN_ANGLE : PEN_UP_ANGLE);
  delay(PEN_SETTLE_MS);
  penIsDown = down;
}

void processLine(char *line) {
  ParsedLine parsed;
  bool hasCommand;
  if (!parseLine(line, parsed, hasCommand)) {
    reportError("unsupported or malformed G-code");
    return;
  }

  if (!hasCommand) {
    Serial.println(F("ok"));
    return;
  }

  float nextFeed = parsed.hasFeedRate ? parsed.feedRateMmMin : feedRateMmMin;
  if (!isfinite(nextFeed) || nextFeed < MIN_FEED_MM_MIN ||
      nextFeed > MAX_FEED_MM_MIN) {
    reportError("feed rate must be 10 to 500 mm/min");
    return;
  }

  long targetSteps[2];
  for (uint8_t axis = 0; axis < 2; ++axis) {
    long currentSteps = positionSteps[axis];
    if (parsed.hasAxis[axis]) {
      long requestedSteps = lround(parsed.axisValueMm[axis] * STEPS_PER_MM[axis]);
      targetSteps[axis] = parsed.absoluteMode
          ? requestedSteps
          : currentSteps + requestedSteps;
    } else {
      targetSteps[axis] = currentSteps;
    }
  }

  bool targetPenDown = penIsDown;
  if (parsed.hasAxis[2]) {
    float z = parsed.axisValueMm[2];
    if (!parsed.absoluteMode) {
      z += penIsDown ? 1.0f : 0.0f;
    }
    if (fabs(z) < 0.001f) {
      targetPenDown = false;
    } else if (fabs(z - 1.0f) < 0.001f) {
      targetPenDown = true;
    } else {
      reportError("Z must be 0 (pen up) or 1 (pen down)");
      return;
    }
  }

  for (uint8_t axis = 0; axis < 2; ++axis) {
    float targetMm = targetSteps[axis] / STEPS_PER_MM[axis];
    if (targetMm < -0.001f || targetMm > MAX_TRAVEL_MM[axis] + 0.001f) {
      reportError("target exceeds configured travel");
      return;
    }
  }

  setPenState(targetPenDown);
  bool hasMovement = parsed.hasAxis[0] || parsed.hasAxis[1];
  int nextMotionMode = parsed.hasMotionMode ? parsed.motionMode : motionMode;
  if (hasMovement && !moveTo(targetSteps, nextFeed, nextMotionMode == 0)) {
    return;
  }

  absoluteMode = parsed.absoluteMode;
  unitScale = parsed.unitScale;
  motionMode = nextMotionMode;
  feedRateMmMin = nextFeed;
  Serial.println(F("ok"));
}

void setup() {
  Serial.begin(9600);
  penServo.attach(PEN_SERVO_PIN);
  penServo.write(PEN_UP_ANGLE);
  delay(PEN_SETTLE_MS);

  pinMode(ENABLE_PIN, OUTPUT);
  digitalWrite(ENABLE_PIN, HIGH);

  for (uint8_t axis = 0; axis < 2; ++axis) {
    pinMode(STEP_PINS[axis], OUTPUT);
    pinMode(DIRECTION_PINS[axis], OUTPUT);
    digitalWrite(STEP_PINS[axis], LOW);
  }
  Serial.println(F("ready"));
}

void loop() {
  while (Serial.available() > 0) {
    char incoming = (char)Serial.read();
    if (incoming == '\r') {
      continue;
    }
    if (incoming == '\n') {
      if (inputOverflow) {
        reportError("line too long");
      } else {
        inputLine[inputLength] = '\0';
        processLine(inputLine);
      }
      inputLength = 0;
      inputOverflow = false;
    } else if (!inputOverflow) {
      if (inputLength < sizeof(inputLine) - 1) {
        inputLine[inputLength++] = incoming;
      } else {
        inputOverflow = true;
      }
    }
  }
}
