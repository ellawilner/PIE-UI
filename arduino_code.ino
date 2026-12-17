#include <ctype.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <Servo.h>

const uint8_t STEP_PINS[2] = {2, 3};
const uint8_t DIRECTION_PINS[2] = {5, 6};
const uint8_t ENABLE_PIN = 8;
const uint8_t PEN_SERVO_PIN = 11;
const uint8_t LIMIT_SWITCH_PINS[2] = {9,10}; // x and y limit switches wired to pin 9,10
const uint8_t LIMIT_PRESSED = HIGH; // switches wired as normally-closed, pressed or wire disconnected = HIGH
const bool HOME_TOWARDS_POSITIVE[2] = {false, false}; // homing siwtches at + end/0 end
const float HOME_SEEK_RATE = 850.0f; // mm/m speed search towards homing switch (adjust if needed)
const bool INVERT_DIRECTION[2] = {true, true}; // invert direction for homing with new TMC2208 drivers
const float HOME_LOCATE = 400.0f; // slow approach for more accuracy 
const float HOME_PULLOFF = 2.0f; // distance to back off after hitting switch

const float STEPS_PER_MM[2] = {42.33f, 40.40f};
const float MAX_TRAVEL_MM[2] = {200.0f, 300.0f};
const float ACCELERATION_MM_SEC2[2] = {40.0f, 40.0f};
const float MIN_FEED_MM_MIN = 10.0f;
const float MAX_FEED_MM_MIN = 500.0f;
const float DRAW_SPEED_MULTIPLIER = 1.25f;
const uint8_t STEP_PULSE_US = 10;

const int PEN_UP_ANGLE = 90;
const int PEN_DOWN_ANGLE = 165;
const uint16_t PEN_SETTLE_MS = 400;
const uint32_t IDLE_DISABLE_MS = 5000; // drivers switch off after waitng this long with no commands
const int KNIFE_DOWN_ANGLE = 10;


long positionSteps[2] = {0, 0};
uint32_t lastActiveAt = 0;
bool motorDriversOn = false;
bool absoluteMode = true;
float unitScale = 1.0f;
float feedRateMmMin = 500.0f;
int motionMode = 1;
bool penIsDown = false;
bool knifeIsDown = false;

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

void enableDrivers() {
  digitalWrite(ENABLE_PIN, LOW);
  motorDriversOn = true;
}

void removeComments(char *line) {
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
}

bool parseLine(char *line, ParsedLine &parsed, bool &hasCommand) {
  memset(&parsed, 0, sizeof(parsed));
  parsed.absoluteMode = absoluteMode;
  parsed.unitScale = unitScale;
  parsed.motionMode = motionMode;
  parsed.feedRateMmMin = feedRateMmMin;
  hasCommand = false;
  removeComments(line);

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

bool targetInTravel(const long targetSteps[2]) {
  for (uint8_t axis = 0; axis < 2; ++axis) {
    float targetMm = targetSteps[axis] / STEPS_PER_MM[axis];
    if (targetMm < -0.001f || targetMm > MAX_TRAVEL_MM[axis] + 0.001f) {
      reportError("target exceeds configured travel");
      return false;
    }
  }
  return true;
}

void setDirection(uint8_t axis, bool positive) {
  digitalWrite(DIRECTION_PINS[axis], (positive != INVERT_DIRECTION[axis]) ? HIGH : LOW);
}

bool moveTo(const long targetSteps[2], float feedMmMin, bool rapid) {
  long deltaSteps[2];
  unsigned long axisSteps[2];
  unsigned long masterSteps = 0;
  double distanceSquared = 0.0;
  double pathAcceleration = INFINITY;

  if (!targetInTravel(targetSteps)) {
    return false;
  }

  for (uint8_t axis = 0; axis < 2; ++axis) {
    deltaSteps[axis] = targetSteps[axis] - positionSteps[axis];
    axisSteps[axis] = labs(deltaSteps[axis]);
    masterSteps = max(masterSteps, axisSteps[axis]);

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
      double limitedAcceleration =
          ACCELERATION_MM_SEC2[axis] * pathLengthMm / deltaMm;
      pathAcceleration = min(pathAcceleration, limitedAcceleration);
    }
  }

  double maxSpeedMmSec =
      (rapid ? MAX_FEED_MM_MIN : feedMmMin) / 60.0;
  double distancePerStepMm = pathLengthMm / masterSteps;

  enableDrivers();
  for (uint8_t axis = 0; axis < 2; ++axis) {
    setDirection(axis, deltaSteps[axis] >= 0);
  }
  delayMicroseconds(5);

  unsigned long accumulator[2] = {0, 0};
  long stepsDone[2] = {0,0}; // count steps at each move so we can check if limit switch is hit
  uint32_t nextStepAt = micros();
  uint32_t lastBusyAt = millis();

  for (unsigned long step = 0; step < masterSteps; ++step) {
    double midpointMm = distancePerStepMm * (step + 0.5);
    double remainingMm = pathLengthMm - midpointMm;
    double rampDistanceMm =
        min(midpointMm, remainingMm);
    double speedSquared =
        min(2.0 * pathAcceleration * rampDistanceMm,
            maxSpeedMmSec * maxSpeedMmSec);
    double stepInterval =
        distancePerStepMm / sqrt(speedSquared) * 1000000.0;
    if (!rapid) {
      stepInterval /= DRAW_SPEED_MULTIPLIER;
    }
    uint32_t stepIntervalUs = (uint32_t)stepInterval;
    stepIntervalUs = max(stepIntervalUs, (uint32_t)1);

    while ((int32_t)(micros() - nextStepAt) < 0) {
      if ((uint32_t)(millis() - lastBusyAt) >= 1000) {
        Serial.println(F("busy"));
        lastBusyAt = millis();
      }
    }

    // allows you to move away from a touched switch and also reports error and stops machine when switch is hit. 
    for (uint8_t axis = 0; axis < 2; ++axis) {
      bool towardSwitch = (deltaSteps[axis]>0) == HOME_TOWARDS_POSITIVE[axis];
      if (axisSteps[axis] > 0 && towardSwitch && digitalRead(LIMIT_SWITCH_PINS[axis]) == LIMIT_PRESSED) {
        for (uint8_t a = 0; a < 2; ++a) {
          positionSteps[a] += deltaSteps[a] >= 0 ? stepsDone[a] : -stepsDone[a];
        }
        reportError("Limit Switch Hit");
        return false;
      }
    }

    for (uint8_t axis = 0; axis < 2; ++axis) {
      accumulator[axis] += axisSteps[axis];
      if (accumulator[axis] >= masterSteps) {
        digitalWrite(STEP_PINS[axis], HIGH);
        accumulator[axis] -= masterSteps;
        ++stepsDone[axis];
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

void setToolState(uint8_t state) {
  if ((state == 0 && !penIsDown && !knifeIsDown) ||
      (state == 1 && penIsDown) ||
      (state == 2 && knifeIsDown)) {
    return;
  }
  int angle = state == 2 ? KNIFE_DOWN_ANGLE
      : state == 1 ? PEN_DOWN_ANGLE : PEN_UP_ANGLE;
  penServo.write(angle);
  delay(PEN_SETTLE_MS);
  penIsDown = state == 1;
  knifeIsDown = state == 2;
}

bool switchHit(uint8_t axis) {
  return digitalRead(LIMIT_SWITCH_PINS [axis])  == LIMIT_PRESSED;
}

// Steps both axes at the same time, each at its own step interval so both run at
// feedMmMin. Each active axis stops on its own: when its switch equals wantHit
// (if checkSwitch), or after maxSteps[axis] steps. Returns false if an axis ran out
// of steps while still waiting for its switch.
bool stepAxis(uint8_t axis, bool positive, unsigned long maxSteps, float feedMmMin, bool checkSwitch, bool wantHit) {
  enableDrivers();
  setDirection(axis, positive);
  delayMicroseconds(5); 

  uint32_t intervalUs = (uint32_t)(60000000.0f / (feedMmMin * STEPS_PER_MM[axis]));
  uint32_t nextStepAt = micros();
  uint32_t lastBusyAt = millis();

  for (unsigned long i = 0; i<maxSteps; ++i) {
    if (checkSwitch && switchHit(axis) == wantHit) {
      return true;
    }
    while ((int32_t)(micros() - nextStepAt) < 0) {
      if ((uint32_t)(millis()- lastBusyAt) >= 1000) {
        Serial.println(F("busy"));
        lastBusyAt = millis();
      }
    }
    digitalWrite(STEP_PINS[axis], HIGH);
    delayMicroseconds(STEP_PULSE_US);
    digitalWrite(STEP_PINS[axis], LOW);
    nextStepAt += intervalUs;
  }
  return checkSwitch ? (switchHit(axis) == wantHit) : true;
}

bool homeAxis(uint8_t axis) {
  bool toward = HOME_TOWARDS_POSITIVE[axis]; // direction that machine runs into switch
  unsigned long pulloffSteps = (unsigned long)(HOME_PULLOFF * STEPS_PER_MM[axis]);
  unsigned long maxSteps = (unsigned long)((MAX_TRAVEL_MM[axis] * 1.2f + HOME_PULLOFF) * STEPS_PER_MM[axis]);

  // if already sitting on the switch, back away first
  if (switchHit(axis) &&
      !stepAxis(axis, !toward, pulloffSteps * 4, HOME_LOCATE, true, false)) {
    return false;
  }
  //HOMING CYCLE
  // Step1. quickly find the swithc during homing cycle
    if (!stepAxis(axis, toward, maxSteps, HOME_SEEK_RATE, true, true)) {
    return false;
  }
  // Step 2. back off slowly until switch releases
  if (!stepAxis(axis, !toward, pulloffSteps * 4, HOME_LOCATE, true, false)) {
    return false;
  }
  // Step3. approach again slowly to get accurate home point
  if (!stepAxis(axis, toward, pulloffSteps *4, HOME_LOCATE, true, true)) {
    return false;
  }
  // Step4. pull away from switch a fixed distance
  stepAxis(axis, !toward, pulloffSteps, HOME_LOCATE, false, false);

  // pulled off spot is the known position
  positionSteps[axis] = HOME_TOWARDS_POSITIVE[axis] ? lround(MAX_TRAVEL_MM[axis] * STEPS_PER_MM[axis]) : 0;
  return true;

}

// homing serial message
void homeAll() {
  setToolState(0);
  if (!homeAxis(0) || !homeAxis(1)) {
    reportError("Homing Failed");
    return;
  }
  Serial.println(F("ok"));
}

void processLine(char *line) {
  char *p = line;
  while (isspace(*p)) {
    ++p;
  }
  // command G28 will start homing cycle
  if ((p[0] == 'G' || p[0] == 'g') && p[1] =='2' && p[2] == '8' && ! isdigit(p[3])) { 
    homeAll();
    return;
  }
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

  float nextFeed =
      parsed.hasFeedRate ? parsed.feedRateMmMin : feedRateMmMin;
  if (!isfinite(nextFeed) ||
      nextFeed < MIN_FEED_MM_MIN ||
      nextFeed > MAX_FEED_MM_MIN) {
    reportError("feed rate must be 10 to 500 mm/min");
    return;
  }

  long targetSteps[2];
  for (uint8_t axis = 0; axis < 2; ++axis) {
    long currentSteps = positionSteps[axis];
    if (parsed.hasAxis[axis]) {
      long requestedSteps =
          lround(parsed.axisValueMm[axis] * STEPS_PER_MM[axis]);
      targetSteps[axis] = parsed.absoluteMode
          ? requestedSteps
          : currentSteps + requestedSteps;
    } else {
      targetSteps[axis] = currentSteps;
    }
  }

  uint8_t currentToolZ = knifeIsDown ? 2 : penIsDown ? 1 : 0;
  uint8_t targetToolZ = currentToolZ;
  if (parsed.hasAxis[2]) {
    float z = parsed.axisValueMm[2];
    if (!parsed.absoluteMode) {
      z += currentToolZ;
    }
    if (fabs(z) < 0.001f) {
      targetToolZ = 0;
    } else if (fabs(z - 1.0f) < 0.001f) {
      targetToolZ = 1;
    } else if (fabs(z - 2.0f) < 0.001f) {
      targetToolZ = 2;
    } else {
      reportError("Z must be 0 (up), 1 (pen down), or 2 (knife down)");
      return;
    }
  }

  if (!targetInTravel(targetSteps)) {
    return;
  }

  setToolState(targetToolZ);
  int nextMotionMode =
      parsed.hasMotionMode ? parsed.motionMode : motionMode;
  bool hasMovement = parsed.hasAxis[0] || parsed.hasAxis[1];
  if (hasMovement &&
      !moveTo(targetSteps, nextFeed, nextMotionMode == 0)) {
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
  pinMode(LIMIT_SWITCH_PINS[0], INPUT_PULLUP); // INPUT_PULLUP activates resistor in arduino chip to pull pin up to 5V to match NC wiring
  pinMode(LIMIT_SWITCH_PINS[1], INPUT_PULLUP);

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
        lastActiveAt = millis();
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

  // standby
  if (motorDriversOn && (uint32_t)(millis() - lastActiveAt) >= IDLE_DISABLE_MS) {
    digitalWrite(ENABLE_PIN, HIGH);   // no current to the motors
    motorDriversOn = false;
  }
}
