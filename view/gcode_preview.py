import math
import re

import pygame
#paper_scale = 0.5 #scales paper width and height to preserve limits
PAPER_WIDTH_MM = 200 #* paper_scale
PAPER_HEIGHT_MM = 278 # paper_scale
PREVIEW_OFFSET = 50 # offsets start for knife clearance
ANIMATION_SPEED_MM_S = 100
WORD_PATTERN = re.compile(r"([A-Z])\s*([-+]?(?:\d+(?:\.\d*)?|\.\d+))")

BACKGROUND = (247, 243, 235)
PAPER = (255, 252, 244)
INK = (42, 44, 50)
TRAVEL = (187, 166, 195)
TOOL_UP = (72, 131, 171)
TOOL_DOWN = (198, 83, 91)
MUTED = (125, 126, 132)
BORDER = (229, 222, 210)



def parse_gcode(source):
    position = {"X": 0.0, "Y": 0.0, "Z": 0.0}
    absolute = True
    unit_scale = 1.0
    motion = None
    segments = []

    for line_number, raw_line in enumerate(source.splitlines(), start=1):
        line = re.sub(r"\([^)]*\)", "", raw_line).split(";", 1)[0].strip().upper()
        if not line:
            continue

        words = WORD_PATTERN.findall(line)
        if not words:
            continue

        g_codes = [float(value) for letter, value in words if letter == "G"]
        m_codes = [float(value) for letter, value in words if letter == "M"]
        if any(code != 2 for code in m_codes):
            raise ValueError(f"Line {line_number}: unsupported M-code.")
        if 2 in m_codes:
            break

        for code in g_codes:
            if code == 20:
                unit_scale = 25.4
            elif code == 21:
                unit_scale = 1.0
            elif code == 90:
                absolute = True
            elif code == 91:
                absolute = False
            elif code in (0, 1):
                motion = int(code)
            else:
                raise ValueError(f"Line {line_number}: unsupported G-code G{code:g}.")

        axes = {
            letter: float(value)
            for letter, value in words
            if letter in position
        }
        if not axes:
            continue
        if motion is None:
            raise ValueError(f"Line {line_number}: axis coordinates have no G0/G1 move.")

        start = (position["X"], position["Y"], position["Z"])
        for axis, value in axes.items():
            value *= unit_scale
            position[axis] = value if absolute else position[axis] + value
        end = (position["X"], position["Y"], position["Z"])
        segments.append((start, end, motion, line_number, raw_line.strip()))

    return segments


def segment_duration(start, end):
    distance = math.sqrt(
        sum((target - current) ** 2 for current, target in zip(start, end))
    )
    return max(distance / ANIMATION_SPEED_MM_S, 0.04)


def paper_position(paper_rect, x, y):
    return (
        round(paper_rect.left + x / PAPER_WIDTH_MM * paper_rect.width) + 0.5*PREVIEW_OFFSET,
        round(paper_rect.top + y / PAPER_HEIGHT_MM * paper_rect.height) + 0.5*PREVIEW_OFFSET,
    )


def draw_route(screen, paper_rect, segments, completed_index, current_position):
    for index, (start, end, motion, _, _) in enumerate(segments):
        start_xy = paper_position(paper_rect, start[0], start[1])
        end_xy = paper_position(paper_rect, end[0], end[1])
        if start_xy == end_xy:
            continue

        drawing_move = motion == 1 and (start[2] > 0 or end[2] > 0)
        route_color = INK if drawing_move else TRAVEL
        planned_color = (218, 210, 199) if drawing_move else (231, 225, 215)
        pygame.draw.line(
            screen, planned_color, start_xy, end_xy, 4 if drawing_move else 2
        )

        if index < completed_index:
            pygame.draw.line(
                screen, route_color, start_xy, end_xy, 5 if drawing_move else 3
            )

    if completed_index < len(segments):
        start, _, motion, _, _ = segments[completed_index]
        drawing_move = motion == 1 and current_position[2] > 0
        if drawing_move:
            start_xy = paper_position(paper_rect, start[0], start[1])
            current_xy = paper_position(
                paper_rect, current_position[0], current_position[1]
            )
            pygame.draw.line(screen, INK, start_xy, current_xy, 5)

    tool_xy = paper_position(paper_rect, current_position[0], current_position[1])
    tool_color = TOOL_DOWN if current_position[2] > 0.5 else TOOL_UP
    pygame.draw.circle(screen, PAPER, tool_xy, 13)
    pygame.draw.circle(screen, tool_color, tool_xy, 9)
    pygame.draw.circle(screen, INK, tool_xy, 9, 2)


class GCodePreview:
    def __init__(self, commands):
        self.segments = parse_gcode("\n".join(commands))
        self.reset()

    def reset(self):
        self.segment_index = 0
        self.segment_elapsed = 0.0
        self.paused = False

    def update(self, delta_time):
        if self.paused:
            return

        self.segment_elapsed += max(delta_time, 0.0)
        while self.segment_index < len(self.segments):
            start, end, _, _, _ = self.segments[self.segment_index]
            duration = segment_duration(start, end)
            if self.segment_elapsed < duration:
                break
            self.segment_elapsed -= duration
            self.segment_index += 1

    def current_state(self):
        if self.segment_index < len(self.segments):
            start, end, _, line_number, command = self.segments[self.segment_index]
            fraction = min(
                self.segment_elapsed / segment_duration(start, end), 1.0
            )
            position = tuple(
                start[axis] + (end[axis] - start[axis]) * fraction
                for axis in range(3)
            )
            return position, line_number, command

        if self.segments:
            return self.segments[-1][1], self.segments[-1][3], "Path complete"
        return (0.0, 0.0, 0.0), 0, "No movement commands"

    def draw(self, screen, paper_rect):
        position, _, _ = self.current_state()
        draw_route(
            screen, paper_rect, self.segments, self.segment_index, position
        )
