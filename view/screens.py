from pathlib import Path
import math

import pygame

from view.gcode_preview import (
    GCodePreview,
    PAPER_HEIGHT_MM as GCODE_PAPER_HEIGHT_MM, 
    PAPER_WIDTH_MM as GCODE_PAPER_WIDTH_MM, 
)


class Screens:
    paper_scale = 0.6  # scales paper width and height to preserve limits
    NAVY = (42, 44, 50)
    IVORY = (250, 247, 238)
    LAVENDER = (187, 166, 195)
    BLUE = (107, 157, 168)
    PURPLE = (148, 92, 161)
    PINK = (198, 116, 128)
    START_GREEN = (83, 140, 96)
    PAUSE_YELLOW = (212, 171, 96)
    CUT_RED = (200, 60, 60)
    BACKGROUND = (247, 243, 235)
    SURFACE = (255, 252, 244)
    MUTED = (125, 126, 132)
    BORDER = (229, 222, 210)
    PAPER_WIDTH_MM = GCODE_PAPER_WIDTH_MM * paper_scale
    PAPER_HEIGHT_MM = GCODE_PAPER_HEIGHT_MM * paper_scale
    PEN_UP_Z = 0  # both pen and knife up
    PEN_DOWN_Z = 1
    KNIFE_DOWN_Z = 2
    KNIFE_X_OFFSET = -43.5  # knife offset from pen (in mm)
    KNIFE_Y_OFFSET = 3.175  # knife y axis offset from pen (in mm)
    OUTLINE_MARGIN = 5.0  # white outline around sticker, adjust if needed
    POINT_OFFSET = 55  # offsets start for knife clearance
    START_CUT = 8  # distance outside the sticker edge to start the lead-in
    OVERCUT_MM = 10  # extra distance past end point to close the cut cleanly
    NUDGE_MM = 1.0  # how far each arrow button moves a placed preset
    SNAP_MM = 0.5  # dragging snaps to this grid
    MIRROR_X = True   # letters come out flipped left-to-right -> True
    MIRROR_Y = False  # letters come out upside-down -> True

    DESIGN_COLORS = (
        PURPLE, BLUE, (146, 155, 133), (193, 142, 112),
        (164, 135, 168), (123, 148, 150), (196, 162, 117), (127, 136, 169)
    )
    PRESET_DESIGNS = {
        1: ("Small Circle", Path("presets") / "preset_1_circle.gcode"),
        2: ("Snowflake", Path("presets") / "preset_2_snowflake.gcode"),
        3: ("Olin", Path("presets") / "preset_3_olin.gcode"),
        4: ("Xuan Kong", Path("presets") / "preset_4_xuan.gcode"),
        5: ("Amon Millner", Path("presets") / "preset_5_amon.gcode"),
        6: ("Georgia Van De Zande", Path("presets") / "preset_6_georgia.gcode"),
        7: ("Kene", Path("presets") / "preset_7_kene.gcode"),
        8: ("David Meeker", Path("presets") / "preset_8_david.gcode"),
    }

    # area to avoid clamp (rectangles in mm)
    CLAMP_AREA = [
        (75, 30, 120, 60),  # y+ x+ clamp X
    ]


    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.paused = False
        self.started = False
        self.homing_started_at = None
        self.homing_state = "idle"  # states: idle, running, done, failed
        self.homing_error = ""
        self.homed = False
        self.selected_design = None
        self.strokes = []
        self.current_stroke = None
        self.is_drawing = False
        self.draw_tool = "freehand"  # "freehand", "line", or "circle"
        self.shape_start = None
        self.shape_preview = None
        self.drawing_gcode = []
        self.cut_gcode = []
        self.gcode_preview = None
        self.job_message = ""
        self.simulation_clock = None
        self.job_error = ""
        self.preset_error = ""
        self.placing = False  # True while dragging a preset onto the paper
        self.preset_dx = 0.0  # how far the preset is moved (mm)
        self.preset_dy = 0.0
        self.drag_start = None  # (mouse_pos, dx, dy) while dragging
        self.preset_cache = {}

        pygame.font.init()
        self.large_font = pygame.font.SysFont("Segoe UI", 52, bold=True)
        self.medium_font = pygame.font.SysFont("Segoe UI", 32, bold=True)
        self.small_font = pygame.font.SysFont("Segoe UI", 20, bold=True)
        self.tiny_font = pygame.font.SysFont("Segoe UI", 16, bold=True)

    def text_creator(self, screen, text, x, y, font, color):
        label = font.render(text, True, color)
        screen.blit(label, label.get_rect(center=(x, y)))

    def draw_header(self, screen):
        pygame.draw.rect(screen, self.SURFACE, (0, 0, self.width, 72))
        pygame.draw.line(screen, self.BORDER, (0, 71), (self.width, 71))
        self.text_creator(screen, "Sticker;WHAT?", 150, 36, self.medium_font, self.NAVY)

        status = "JOB PAUSED" if self.paused else (
            "JOB IN PROGRESS" if self.started else (
                "SERIAL ERROR" if self.job_error else "DEVICE READY"
            )
        )
        color = (
            self.PINK if self.job_error and not self.started and not self.paused
            else self.PURPLE if self.started
            else (83, 140, 96)
        )
        label = self.tiny_font.render(status, True, color)
        screen.blit(label, label.get_rect(midright=(self.width - 48, 36)))

    def draw_card(self, screen, rect, selected=False):
        pygame.draw.rect(screen, (235, 226, 212), rect.move(0, 3), border_radius=12)
        pygame.draw.rect(screen, self.SURFACE, rect, border_radius=12)
        color = self.PURPLE if selected else self.BORDER
        pygame.draw.rect(screen, color, rect, 2 if selected else 1, border_radius=12)

    def button_creator(
        self, screen, events, text, x, y, width, height, color, enabled=True,
        text_color=None, disabled_color=None
    ):
        button = pygame.Rect(0, 0, width, height)
        button.center = (x, y)
        hovered = enabled and button.collidepoint(pygame.mouse.get_pos())
        fill = tuple(min(channel + 16, 255) for channel in color) if hovered else (
            color if enabled else (
                disabled_color if disabled_color is not None else self.BORDER
            )
        )
        pygame.draw.rect(screen, fill, button, border_radius=12)
        label_color = (
            self.MUTED if not enabled and disabled_color is None
            else text_color if text_color is not None
            else self.IVORY
        )
        self.text_creator(
            screen, text, x, y, self.small_font, label_color
        )
        return enabled and any(
            event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and button.collidepoint(event.pos)
            for event in events
        )

    def _draw_mm_grid(self, screen, paper, width_mm=None, height_mm=None):
        width_mm = width_mm or self.PAPER_WIDTH_MM
        height_mm = height_mm or self.PAPER_HEIGHT_MM
        grid_step_mm = 20
        major_step_mm = 60
        grid_clip = screen.get_clip()
        screen.set_clip(paper)

        mm_x = 0
        while mm_x <= width_mm:
            px = int(round(paper.left + (mm_x / width_mm) * paper.width))
            line_color = (205, 198, 186) if (mm_x % major_step_mm == 0) else (238, 232, 222)
            pygame.draw.line(screen, line_color, (px, paper.top), (px, paper.bottom), 1)
            mm_x += grid_step_mm

        mm_y = 0
        while mm_y <= height_mm:
            py = int(round(paper.top + (mm_y / height_mm) * paper.height))
            line_color = (205, 198, 186) if (mm_y % major_step_mm == 0) else (238, 232, 222)
            pygame.draw.line(screen, line_color, (paper.left, py), (paper.right, py), 1)
            mm_y += grid_step_mm

        screen.set_clip(grid_clip)

    # HOME SCREEN
    def back_arrow(self, screen, events, enabled=True):
        """Round back-arrow button in the top-left corner. True when clicked."""
        cx, cy, r = 48, 112, 24
        hovered = enabled and (
            (pygame.mouse.get_pos()[0] - cx) ** 2
            + (pygame.mouse.get_pos()[1] - cy) ** 2 <= r * r
        )
        fill = self.LAVENDER if hovered else self.SURFACE
        pygame.draw.circle(screen, fill, (cx, cy), r)
        pygame.draw.circle(screen, self.BORDER, (cx, cy), r, 2)
        color = self.NAVY if enabled else self.MUTED
        pygame.draw.line(screen, color, (cx + 9, cy), (cx - 9, cy), 3)
        pygame.draw.line(screen, color, (cx - 9, cy), (cx - 1, cy - 8), 3)
        pygame.draw.line(screen, color, (cx - 9, cy), (cx - 1, cy + 8), 3)
        return enabled and any(
            e.type == pygame.MOUSEBUTTONDOWN and e.button == 1
            and (e.pos[0] - cx) ** 2 + (e.pos[1] - cy) ** 2 <= r * r
            for e in events
        )

    def homescreen(self, screen, events):
        screen.fill(self.BACKGROUND)
        self.draw_header(screen)
        center = self.width // 2

        self.text_creator(screen, "PIE FINAL PROJECT", center, 168, self.tiny_font, self.PURPLE)
        self.text_creator(screen, "Create your own stickers!", center, 213, self.large_font, self.NAVY)
        self.text_creator(screen, "Choose your settings and begin :)", center, 274, self.small_font, self.MUTED)
        pygame.draw.line(screen, self.LAVENDER, (center - 28, 314), (center + 28, 314), 3)

        home_card_width = min(1040, self.width - 80)
        start_card = pygame.Rect(
            center - home_card_width // 2, 342, home_card_width, 160
        )
        self.draw_card(screen, start_card)
        self.text_creator(screen, "Get Started", center, start_card.y + 37,
                          self.medium_font, self.NAVY)
        actions = [
            ("Homing", "homing", True),
            ("Preset Designs", "select_design", True),
            ("Draw Design", "draw_design", True),
            ("Simulate", "simulate", bool(self.drawing_gcode)),
        ]
        action_gap = 20
        action_width = min(
            220,
            (start_card.width - 80 - (len(actions) - 1) * action_gap)
            // len(actions),
        )
        action_group_width = (
            len(actions) * action_width + (len(actions) - 1) * action_gap
        )
        first_action_x = (
            center - action_group_width // 2 + action_width // 2
        )
        for index, (label, action, enabled) in enumerate(actions):
            x = first_action_x + index * (action_width + action_gap)
            if self.button_creator(
                screen, events, label, x, start_card.y + 105,
                action_width, 54,
                self.BLUE, enabled=enabled
            ):
                return action

        controls = pygame.Rect(
            center - home_card_width // 2, 557, home_card_width, 160
        )
        self.draw_card(screen, controls)
        self.text_creator(screen, "Job Controls", center, controls.y + 38, self.medium_font, self.NAVY)
        button_y = controls.y + 105
        control_gap = 50
        control_width = min(
            220, (controls.width - 80 - 2 * control_gap) // 3
        )
        control_group_width = 3 * control_width + 2 * control_gap
        first_control_x = (
            center - control_group_width // 2 + control_width // 2
        )

        if self.button_creator(
            screen, events, "In Progress..." if self.started else "Start Job",
            first_control_x, button_y, control_width, 54,
            self.START_GREEN if self.started else self.BLUE,
            enabled=not self.started, disabled_color=self.START_GREEN
        ):
            return "start_job"

        if self.button_creator(
            screen, events, "Resume Job" if self.paused else "Pause Job",
            first_control_x + control_width + control_gap, button_y,
            control_width, 54,
            self.PAUSE_YELLOW,
            enabled=self.started or self.paused
        ):
            self.paused = not self.paused
            return "resume_job" if not self.paused else "pause_job"

        if self.button_creator(
            screen, events, "Stop Job",
            first_control_x + 2 * (control_width + control_gap), button_y,
            control_width, 54, self.PINK, enabled=self.started or self.paused
        ):
            self.started, self.paused = False, False
            return "stop_job"

        if self.job_error:
            self.text_creator(
                screen,
                self.job_error,
                center,
                controls.bottom + 18,
                self.tiny_font,
                self.PINK,
            )
        return None

    def save_gcode(self):
        file_path = Path(__file__).resolve().parent.parent / "drawing.gcode"
        with file_path.open("w", encoding="utf-8", newline="\n") as output:
            output.write("\n".join(self.drawing_gcode) + "\n")
        return file_path

    # PRESET HELPERS

    def _cut_to_paper(self, x, y):
        # the blade lands at the carriage position minus the knife offset
        return x - self.KNIFE_X_OFFSET, y - self.KNIFE_Y_OFFSET

    def _get_preset(self, design_number):
        """Reads a preset file once and keeps its pen/cut lines and move limits."""
        if design_number in self.preset_cache:
            return self.preset_cache[design_number]
        preset = self.PRESET_DESIGNS.get(design_number)
        data = None
        if preset is not None:
            path = Path(__file__).resolve().parent.parent / preset[1]
            try:
                commands = [
                    line.strip()
                    for line in path.read_text(encoding="utf-8").splitlines()
                    if line.strip()
                ]
            except OSError:
                commands = []
            if commands:
                pen, cut = self._parse_preset_lines(commands)
                data = {
                    "commands": commands,
                    "pen": pen,
                    "cut": cut,
                    "limits": self._preset_shift_limits(commands),
                }
        self.preset_cache[design_number] = data
        return data

    def _parse_preset_lines(self, commands):
        """Returns (pen_lines, cut_lines) as lists of ((x1, y1), (x2, y2))."""
        pen, cut = [], []
        x = y = z = 0.0
        for raw in commands:
            parts = raw.split()
            if not parts or parts[0] not in ("G0", "G1"):
                continue
            nx, ny, nz = x, y, z
            for token in parts[1:]:
                try:
                    value = float(token[1:])
                except ValueError:
                    continue
                if token[0] == "X":
                    nx = value
                elif token[0] == "Y":
                    ny = value
                elif token[0] == "Z":
                    nz = value
            if parts[0] == "G1" and z > 0 and nz > 0 and (nx, ny) != (x, y):
                target = cut if nz >= self.KNIFE_DOWN_Z else pen
                target.append(((x, y), (nx, ny)))
            x, y, z = nx, ny, nz
        return pen, cut

    def _preset_shift_limits(self, commands):
        # how far the preset can move before the pen or knife leaves the paper
        x_lo = y_lo = -1e9
        x_hi = y_hi = 1e9
        for line in commands:
            parts = line.split()
            if not parts or parts[0] not in ("G0", "G1"):
                continue
            v = {
                t[0]: float(t[1:]) for t in parts[1:]
                if len(t) > 1 and t[0] in "XYZ"
            }
            if "X" not in v or "Y" not in v:
                continue
            z = v.get("Z", 0)
            if z >= self.KNIFE_DOWN_Z:  # knife moves
                bx = (0, GCODE_PAPER_WIDTH_MM + self.KNIFE_X_OFFSET)
                by = (self.KNIFE_Y_OFFSET,
                      GCODE_PAPER_HEIGHT_MM + self.KNIFE_Y_OFFSET)
            elif z > 0:  # pen moves
                bx = (0, GCODE_PAPER_WIDTH_MM)
                by = (0, GCODE_PAPER_HEIGHT_MM)
            else:
                continue
            x_lo = max(x_lo, bx[0] - v["X"])
            x_hi = min(x_hi, bx[1] - v["X"])
            y_lo = max(y_lo, by[0] - v["Y"])
            y_hi = min(y_hi, by[1] - v["Y"])
        return (x_lo, x_hi), (y_lo, y_hi)

    def _set_preset_offset(self, dx, dy):
        data = self._get_preset(self.selected_design)
        if not data:
            return
        (x_lo, x_hi), (y_lo, y_hi) = data["limits"]
        snap = self.SNAP_MM
        dx = round(dx / snap) * snap
        dy = round(dy / snap) * snap
        self.preset_dx = min(max(dx, x_lo), x_hi)
        self.preset_dy = min(max(dy, y_lo), y_hi)

    def _shift_gcode(self, commands, dx, dy):
        shifted = []
        for line in commands:
            parts = line.split()
            if parts and parts[0] in ("G0", "G1"):
                new = [parts[0]]
                for token in parts[1:]:
                    if token[0] == "X":
                        token = "X%.2f" % (float(token[1:]) + dx)
                    elif token[0] == "Y":
                        token = "Y%.2f" % (float(token[1:]) + dy)
                    new.append(token)
                line = " ".join(new)
            shifted.append(line)
        return shifted

    def load_selected_preset(self):
        preset = self.PRESET_DESIGNS.get(self.selected_design)
        if preset is None:
            self.preset_error = "Select an available preset."
            return False

        preset_name = preset[0]
        data = self._get_preset(self.selected_design)
        if not data:
            self.preset_error = f"Could not load {preset_name}."
            return False

        commands = self._shift_gcode(
            data["commands"], self.preset_dx, self.preset_dy
        )
        try:
            GCodePreview(commands)
        except ValueError as exc:
            self.preset_error = f"Could not load {preset_name}: {exc}"
            return False

        self.drawing_gcode = commands
        self.cut_gcode = []
        self.preset_error = ""
        self.job_error = ""
        return True

    def _draw_preset_thumbnail(self, screen, rect, data, color):
        """Draws the real preset (pen in color, cut in red) inside rect."""
        pen = data["pen"]
        cut = [
            (self._cut_to_paper(*a), self._cut_to_paper(*b))
            for a, b in data["cut"]
        ]
        points = [p for seg in pen + cut for p in seg]
        if not points:
            return
        min_x = min(p[0] for p in points)
        max_x = max(p[0] for p in points)
        min_y = min(p[1] for p in points)
        max_y = max(p[1] for p in points)
        span_x = max(max_x - min_x, 1.0)
        span_y = max(max_y - min_y, 1.0)
        scale = min(rect.width / span_x, rect.height / span_y)
        off_x = rect.centerx - (min_x + span_x / 2) * scale
        off_y = rect.centery - (min_y + span_y / 2) * scale

        def to_px(p):
            return (off_x + p[0] * scale, off_y + p[1] * scale)

        for a, b in pen:
            pygame.draw.line(screen, color, to_px(a), to_px(b), 1)
        for a, b in cut:
            pygame.draw.line(screen, self.CUT_RED, to_px(a), to_px(b), 2)

    # HOMING SCREEN

    def homing_screen(self, screen, events):
        running = self.homing_state == "running"
        done = self.homing_state == "done"
        failed = self.homing_state == "failed"

        screen.fill(self.BACKGROUND)
        self.draw_header(screen)
        if self.back_arrow(screen, events, enabled=self.homing_state != "running"):
            return "home"
        center = self.width // 2
        if done:
            subtitle = "Homing Complete! Device is ready"
        elif failed:
            subtitle = "Homing Failed"
        else:
            subtitle = "Device is homing..."
        self.text_creator(screen, "Homing", center, 235, self.large_font, self.NAVY)
        self.text_creator(screen, subtitle, center, 300, self.small_font, self.MUTED)

        card = pygame.Rect(center - 320, 352, 640, 205)
        self.draw_card(screen, card)
        headline = "Done!" if done else ("Homing failed" if failed else "Please wait...")
        headline_color = self.PURPLE if done else (self.PINK if failed else self.NAVY)
        self.text_creator(screen, headline, center, card.y + 58,
                          self.medium_font, headline_color)

        bar = pygame.Rect(card.x + 70, card.y + 112, card.width - 140, 10)
        pygame.draw.rect(screen, self.BORDER, bar, border_radius=5)
        if done:
            pygame.draw.rect(screen, self.PURPLE, bar, border_radius=5)
        elif running:
            t = (pygame.time.get_ticks() % 1600) / 1600
            block = pygame.Rect(0, bar.y, 120, bar.height)
            block.x = bar.x + int((bar.width - block.width) * (1 - abs(2 * t - 1)))
            pygame.draw.rect(screen, self.PURPLE, block, border_radius=5)

        if failed and self.homing_error:
            self.text_creator(screen, self.homing_error, center, card.y + 160,
                              self.tiny_font, self.PINK)

        if self.button_creator(screen, events, "Back to Home", center, 650,
                               250, 58, self.BLUE, enabled=not running):
            return "home"
        return None

    # DESIGN SELECTION SCREEN

    def select_design_screen(self, screen, events):
        if self.placing and self.selected_design is not None:
            return self.place_design_screen(screen, events)

        screen.fill(self.BACKGROUND)
        self.draw_header(screen)
        if self.back_arrow(screen, events):
            return "home"
        center = self.width // 2
        self.text_creator(screen, "Select a Design", center, 156, self.large_font, self.NAVY)
        self.text_creator(screen, "Choose one design to continue.", center, 210, self.small_font, self.MUTED)

        card_width, card_height, gap = 240, 200, 24
        start_x = (self.width - (4 * card_width + 3 * gap)) // 2
        start_y = 260
        for index, color in enumerate(self.DESIGN_COLORS):
            row, col = divmod(index, 4)
            card = pygame.Rect(
                start_x + col * (card_width + gap),
                start_y + row * (card_height + gap),
                card_width, card_height
            )
            design_number = index + 1
            preset = self.PRESET_DESIGNS.get(design_number)
            selected = self.selected_design == design_number
            self.draw_card(screen, card, selected)
            if preset:
                data = self._get_preset(design_number)
                art = pygame.Rect(0, 0, card_width - 60, card_height - 70)
                art.center = (card.centerx, card.y + 82)
                if data:
                    self._draw_preset_thumbnail(screen, art, data, color)
                else:
                    pygame.draw.circle(screen, color, art.center, 60, width=5)
                self.text_creator(
                    screen, preset[0], card.centerx, card.bottom - 24,
                    self.tiny_font, self.NAVY
                )
            else:
                self.text_creator(
                    screen,
                    "Design %d" % design_number,
                    card.centerx,
                    card.y + 130,
                    self.medium_font,
                    self.MUTED,
                )
                self.text_creator(
                    screen, "Coming soon", card.centerx, card.y + 169,
                    self.tiny_font, self.MUTED
                )

            for event in events:
                if (
                    preset
                    and event.type == pygame.MOUSEBUTTONDOWN
                    and event.button == 1
                    and card.collidepoint(event.pos)
                ):
                    self.selected_design = design_number
                    self.preset_dx = 0.0
                    self.preset_dy = 0.0
                    self.preset_error = ""

        has_choice = self.selected_design is not None
        if self.button_creator(screen, events, "Place Design", center - 150,
                               self.height - 150, 250, 58, self.PURPLE,
                               enabled=has_choice):
            self.placing = True
            self.drag_start = None
            return None
        if self.button_creator(screen, events, "Confirm", center + 150,
                               self.height - 150, 250, 58, self.BLUE,
                               enabled=has_choice):
            if not self.load_selected_preset():
                return None
            return "home"
        if self.preset_error:
            self.text_creator(
                screen, self.preset_error, center, self.height - 202,
                self.tiny_font, self.PINK
            )
        return None

    # PLACE DESIGN SCREEN (drag the preset where you want it on the paper)

    def place_design_screen(self, screen, events):
        data = self._get_preset(self.selected_design)
        if not data:
            self.placing = False
            return None

        screen.fill(self.BACKGROUND)
        self.draw_header(screen)
        if self.back_arrow(screen, events):
            self.placing = False
            self.drag_start = None
            return None
        center = self.width // 2
        self.text_creator(screen, "Place Your Design", center, 127, self.large_font, self.NAVY)
        self.text_creator(
            screen,
            "Drag the design on the page, or use the arrows.",
            center, 175, self.small_font, self.MUTED
        )

        paper = self._drawing_paper_rect()
        if paper.left < 185:
            shift = 185 - paper.left
            paper.x = min(paper.x + shift, self.width - paper.width - 24)

        # dragging
        for event in events:
            if (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
                    and paper.collidepoint(event.pos)):
                self.drag_start = (event.pos, self.preset_dx, self.preset_dy)
            elif event.type == pygame.MOUSEMOTION and self.drag_start:
                (sx, sy), start_dx, start_dy = self.drag_start
                self._set_preset_offset(
                    start_dx + (event.pos[0] - sx) / paper.width * GCODE_PAPER_WIDTH_MM,
                    start_dy + (event.pos[1] - sy) / paper.height * GCODE_PAPER_HEIGHT_MM,
                )
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                self.drag_start = None

        pygame.draw.rect(screen, (235, 226, 211), paper.move(0, 4), border_radius=5)
        pygame.draw.rect(screen, self.SURFACE, paper, border_radius=5)
        self._draw_mm_grid(
            screen, paper, GCODE_PAPER_WIDTH_MM, GCODE_PAPER_HEIGHT_MM
        )

        def to_px(x, y):
            return (
                paper.left + x / GCODE_PAPER_WIDTH_MM * paper.width,
                paper.top + y / GCODE_PAPER_HEIGHT_MM * paper.height,
            )

        clip = screen.get_clip()
        screen.set_clip(paper)
        dx, dy = self.preset_dx, self.preset_dy
        for a, b in data["pen"]:
            pygame.draw.line(
                screen, self.NAVY,
                to_px(a[0] + dx, a[1] + dy), to_px(b[0] + dx, b[1] + dy), 2
            )
        for a, b in data["cut"]:
            ax, ay = self._cut_to_paper(a[0] + dx, a[1] + dy)
            bx, by = self._cut_to_paper(b[0] + dx, b[1] + dy)
            pygame.draw.line(screen, self.CUT_RED, to_px(ax, ay), to_px(bx, by), 2)
        screen.set_clip(clip)
        pygame.draw.rect(screen, self.BORDER, paper, 1, border_radius=5)

        # arrow pad (1 mm per click)
        pad_x = max(92, paper.left - 102)
        pad_y = max(290, paper.top + 140)
        step = self.NUDGE_MM
        if self.button_creator(screen, events, "^", pad_x, pad_y - 50, 46, 46, self.BLUE):
            self._set_preset_offset(self.preset_dx, self.preset_dy - step)
        if self.button_creator(screen, events, "<", pad_x - 50, pad_y, 46, 46, self.BLUE):
            self._set_preset_offset(self.preset_dx - step, self.preset_dy)
        if self.button_creator(screen, events, ">", pad_x + 50, pad_y, 46, 46, self.BLUE):
            self._set_preset_offset(self.preset_dx + step, self.preset_dy)
        if self.button_creator(screen, events, "v", pad_x, pad_y + 50, 46, 46, self.BLUE):
            self._set_preset_offset(self.preset_dx, self.preset_dy + step)
        if self.button_creator(screen, events, "Reset", pad_x, pad_y + 120, 140, 42,
                               self.PAUSE_YELLOW):
            self.preset_dx = 0.0
            self.preset_dy = 0.0
        self.text_creator(screen, "X %+.1f mm" % self.preset_dx, pad_x,
                          pad_y + 165, self.tiny_font, self.NAVY)
        self.text_creator(screen, "Y %+.1f mm" % self.preset_dy, pad_x,
                          pad_y + 187, self.tiny_font, self.NAVY)

        if self.button_creator(screen, events, "Back", center - 160,
                               self.height - 100, 220, 58, self.PINK):
            self.placing = False
            self.drag_start = None
            return None
        if self.button_creator(screen, events, "Confirm", center + 160,
                               self.height - 100, 280, 58, self.PURPLE):
            self.placing = False
            self.drag_start = None
            if not self.load_selected_preset():
                return None
            return "home"
        return None

    # DRAWING SCREEN

    def _drawing_paper_rect(self):
        center = self.width // 2
        paper_width = int(0.9 * min(
            self.width - 200,
            int(
                (self.height - 300)
                * self.PAPER_WIDTH_MM / self.PAPER_HEIGHT_MM
            )
        ))
        paper_height = int(
            paper_width * self.PAPER_HEIGHT_MM / self.PAPER_WIDTH_MM
        )
        paper = pygame.Rect(0, 0, paper_width, paper_height)
        paper.center = (center, self.height // 2 + 23)
        return paper

    def _build_shape_stroke(self, paper, start_pos, end_pos):
        sx = min(max(start_pos[0], paper.left), paper.right)
        sy = min(max(start_pos[1], paper.top), paper.bottom)
        ex = min(max(end_pos[0], paper.left), paper.right)
        ey = min(max(end_pos[1], paper.top), paper.bottom)

        if self.draw_tool == "line":
            dist = math.hypot(ex - sx, ey - sy)
            steps = max(int(dist / 4), 2)
            return [
                (
                    round(sx + (ex - sx) * (i / steps), 1),
                    round(sy + (ey - sy) * (i / steps), 1),
                )
                for i in range(steps + 1)
            ]

        if self.draw_tool == "circle":
            radius = math.hypot(ex - sx, ey - sy)
            if radius < 1.0:
                return [(round(sx, 1), round(sy, 1))]
            steps = max(int(2 * math.pi * radius / 4), 24)
            pts = []
            for i in range(steps + 1):
                angle = 2 * math.pi * (i / steps)
                px = min(max(sx + radius * math.cos(angle), paper.left), paper.right)
                py = min(max(sy + radius * math.sin(angle), paper.top), paper.bottom)
                pts.append((round(px, 1), round(py, 1)))
            return pts

        return []

    def draw_screen(self, screen, events):
        screen.fill(self.BACKGROUND)
        self.draw_header(screen)
        if self.back_arrow(screen, events):
            return "home"
        center = self.width // 2
        self.text_creator(screen, "Draw Your Design", center, 127, self.large_font, self.NAVY)
        self.text_creator(
            screen,
            "Click and drag on the page to draw.",
            center,
            175,
            self.small_font,
            self.MUTED,
        )

        paper = self._drawing_paper_rect()
        if paper.left < 185:
            shift = 185 - paper.left
            paper.x = min(paper.x + shift, self.width - paper.width - 24)

        pygame.draw.rect(screen, (235, 226, 211), paper.move(0, 4), border_radius=5)
        pygame.draw.rect(screen, self.SURFACE, paper, border_radius=5)

        tool_x = max(92, paper.left - 102)
        base_tool_y = max(210, paper.top + 32)
        tools = [
            ("Freehand", "freehand"),
            ("Line", "line"),
            ("Circle", "circle"),
        ]
        for index, (label, tool_name) in enumerate(tools):
            ty = base_tool_y + index * 56
            is_active = self.draw_tool == tool_name
            btn_color = self.PURPLE if is_active else self.BLUE
            if self.button_creator(screen, events, label, tool_x, ty, 140, 42, btn_color):
                self.draw_tool = tool_name
                self.is_drawing = False
                self.current_stroke = None
                self.shape_start = None
                self.shape_preview = None

        undo_y = base_tool_y + len(tools) * 56 + 12
        if self.button_creator(
            screen, events, "Undo", tool_x, undo_y, 140, 42,
            self.PAUSE_YELLOW, enabled=bool(self.strokes)
        ):
            self.strokes.pop()
            self.is_drawing = False
            self.current_stroke = None
            self.shape_start = None
            self.shape_preview = None

        self._draw_mm_grid(screen, paper)

        grid_clip = screen.get_clip()
        screen.set_clip(paper)

        for stroke in self.strokes:
            if len(stroke) > 1:
                pygame.draw.lines(screen, self.NAVY, False, stroke, 3)
            elif stroke:
                pygame.draw.circle(screen, self.NAVY, stroke[0], 2)

        if self.shape_start is not None and self.shape_preview is not None:
            sx, sy = self.shape_start
            ex, ey = self.shape_preview
            if self.draw_tool == "line":
                pygame.draw.line(screen, self.PURPLE, (sx, sy), (ex, ey), 2)
            elif self.draw_tool == "circle":
                radius = int(round(math.hypot(ex - sx, ey - sy)))
                if radius >= 1:
                    pygame.draw.circle(screen, self.PURPLE, (int(sx), int(sy)), radius, 2)

        screen.set_clip(grid_clip)
        pygame.draw.rect(screen, self.BORDER, paper, 1, border_radius=5)

        if self.button_creator(screen, events, "Reset Drawing", center - 160,
                               self.height - 100, 220, 58, self.PINK):
            self.is_drawing = False
            self.current_stroke = None
            self.shape_start = None
            self.shape_preview = None
            self.drawing_gcode = []
            self.cut_gcode = []
            self.strokes = []

        if self.button_creator(screen, events, "Confirm Drawing", center + 160,
                               self.height - 100, 280, 58, self.PURPLE):
            self.is_drawing = False
            self.current_stroke = None
            self.shape_start = None
            self.shape_preview = None
            self.drawing_gcode = self.convert_to_gcode(paper)
            self.save_gcode()
            return "home"

        for event in events:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and paper.collidepoint(event.pos):
                if self.draw_tool == "freehand":
                    self.is_drawing = True
                    self.current_stroke = [event.pos]
                    self.strokes.append(self.current_stroke)
                else:
                    self.shape_start = event.pos
                    self.shape_preview = event.pos
            elif event.type == pygame.MOUSEMOTION:
                if self.draw_tool == "freehand" and self.is_drawing:
                    if paper.collidepoint(event.pos) and event.pos != self.current_stroke[-1]:
                        self.current_stroke.append(event.pos)
                elif self.shape_start is not None:
                    self.shape_preview = event.pos
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                if self.draw_tool == "freehand":
                    self.is_drawing = False
                    self.current_stroke = None
                elif self.shape_start is not None:
                    end_pos = event.pos if paper.collidepoint(event.pos) else (self.shape_preview or self.shape_start)
                    stroke = self._build_shape_stroke(paper, self.shape_start, end_pos)
                    if stroke:
                        self.strokes.append(stroke)
                    self.shape_start = None
                    self.shape_preview = None
        return None

    def start_simulation(self):
        self.gcode_preview = GCodePreview(self.drawing_gcode)
        self.simulation_clock = pygame.time.Clock()

    def simulate_screen(self, screen, events):
        preview = self.gcode_preview
        if preview is None:
            self.start_simulation()
            preview = self.gcode_preview

        preview.update(self.simulation_clock.tick(60) / 1000)
        screen.fill(self.BACKGROUND)
        self.draw_header(screen)
        if self.back_arrow(screen, events):
            return "home"
        center = self.width // 2
        self.text_creator(
            screen, "Toolhead Simulation", center, 118, self.large_font, self.NAVY
        )

        paper = self._drawing_paper_rect()
        paper.centery = self.height // 2 - 9
        pygame.draw.rect(screen, (235, 226, 211), paper.move(0, 4), border_radius=5)
        pygame.draw.rect(screen, self.SURFACE, paper, border_radius=5)
        self._draw_mm_grid(screen, paper)
        pygame.draw.rect(screen, self.BORDER, paper, 1, border_radius=5)
        preview.draw(screen, paper)

        position, line_number, command = preview.current_state()
        z_status = "DOWN" if position[2] > 0.5 else "UP"
        z_color = self.PINK if z_status == "DOWN" else self.BLUE
        self.text_creator(
            screen, "Line %d: %s" % (line_number, command),
            center, self.height - 163, self.tiny_font, self.NAVY
        )
        self.text_creator(
            screen,
            "X %.2f   Y %.2f   Z %.2f (%s)" % (
                position[0], position[1], position[2], z_status
            ),
            center, self.height - 139, self.small_font, z_color
        )

        button_y = self.height - 83
        if self.button_creator(
            screen, events, "Resume" if preview.paused else "Pause",
            center - 220, button_y, 170, 52, self.PAUSE_YELLOW
        ):
            preview.paused = not preview.paused
        if self.button_creator(
            screen, events, "Restart", center, button_y, 170, 52, self.PURPLE
        ):
            preview.reset()
        if self.button_creator(
            screen, events, "Back to Home", center + 220, button_y,
            190, 52, self.BLUE
        ):
            return "home"
        return None

    # DRAWING CONVERSION

    def convert_to_gcode(self, paper):
        commands1 = ["G21", "G90"]
        for stroke in self.strokes:
            if not stroke:
                continue
            points = [
                (
                    round((x - paper.left) / paper.width * self.PAPER_WIDTH_MM, 2) + self.POINT_OFFSET,
                    round((y - paper.top) / paper.height * self.PAPER_HEIGHT_MM, 2) + self.POINT_OFFSET,
                )
                for x, y in stroke
            ]
            first, last = points[0], points[-1]
            commands1.append(
                f"G0 X{first[0]:.2f} Y{first[1]:.2f} Z{self.PEN_UP_Z:.2f}"
            )
            commands1.append(
                f"G1 X{first[0]:.2f} Y{first[1]:.2f} Z{self.PEN_DOWN_Z:.2f}"
            )
            commands1.extend(
                f"G1 X{x:.2f} Y{y:.2f} Z{self.PEN_DOWN_Z:.2f}"
                for x, y in points[1:]
            )
            commands1.append(
                f"G0 X{last[0]:.2f} Y{last[1]:.2f} Z{self.PEN_UP_Z:.2f}"
            )

        all_mm_points = [
            (
                (x - paper.left) / paper.width * self.PAPER_WIDTH_MM,
                (y - paper.top) / paper.height * self.PAPER_HEIGHT_MM,
            )
            for stroke in self.strokes
            for x, y in stroke
        ]
        if not all_mm_points:
            return []

        xs = [p[0] for p in all_mm_points]
        ys = [p[1] for p in all_mm_points]
        center_x = (min(xs) + max(xs)) / 2
        center_y = (min(ys) + max(ys)) / 2

        cut_width = max(max(xs) - min(xs), 1.0)
        cut_height = max(max(ys) - min(ys), 1.0)

        scale_x = (cut_width + 2 * self.OUTLINE_MARGIN) / cut_width
        scale_y = (cut_height + 2 * self.OUTLINE_MARGIN) / cut_height

        commands2 = ["G21", "G90"]

        first_stroke = next((s for s in self.strokes if s), None)
        if first_stroke:
            stroke_cut_points = []
            for px, py in first_stroke:
                mm_x = (px - paper.left) / paper.width * self.PAPER_WIDTH_MM
                mm_y = (py - paper.top) / paper.height * self.PAPER_HEIGHT_MM
                scaled_x = center_x + (mm_x - center_x) * scale_x
                scaled_y = center_y + (mm_y - center_y) * scale_y

                knife_x = round(scaled_x + self.POINT_OFFSET + self.KNIFE_X_OFFSET, 2)
                knife_y = round(scaled_y + self.POINT_OFFSET + self.KNIFE_Y_OFFSET, 2)
                stroke_cut_points.append((knife_x, knife_y))

            first = stroke_cut_points[0]

            knife_center_x = center_x + self.POINT_OFFSET + self.KNIFE_X_OFFSET
            knife_center_y = center_y + self.POINT_OFFSET + self.KNIFE_Y_OFFSET

            out_vx = first[0] - knife_center_x
            out_vy = first[1] - knife_center_y
            out_len = math.hypot(out_vx, out_vy) or 1.0
            out_ux, out_uy = out_vx / out_len, out_vy / out_len

            ref_pt = next(
                (pt for pt in stroke_cut_points[1:] if math.hypot(pt[0] - first[0], pt[1] - first[1]) >= 2.0),
                stroke_cut_points[-1],
            )
            tan_vx, tan_vy = ref_pt[0] - first[0], ref_pt[1] - first[1]
            tan_len = math.hypot(tan_vx, tan_vy)
            if tan_len > 1e-6:
                tan_ux, tan_uy = tan_vx / tan_len, tan_vy / tan_len
            else:
                tan_ux, tan_uy = -out_uy, out_ux

            lead_x = round(first[0] + out_ux * self.START_CUT - tan_ux * (self.START_CUT * 0.5), 2)
            lead_y = round(first[1] + out_uy * self.START_CUT - tan_uy * (self.START_CUT * 0.5), 2)

            if len(stroke_cut_points) >= 2:
                prev = stroke_cut_points[-2]
                last = stroke_cut_points[-1]
                end_vx, end_vy = last[0] - prev[0], last[1] - prev[1]
            else:
                last = first
                end_vx, end_vy = tan_ux, tan_uy
            end_len = math.hypot(end_vx, end_vy) or 1.0
            end_ux, end_uy = end_vx / end_len, end_vy / end_len

            overcut_x = round(last[0] + end_ux * self.OVERCUT_MM, 2)
            overcut_y = round(last[1] + end_uy * self.OVERCUT_MM, 2)

            commands2.append(
                f"G0 X{lead_x:.2f} Y{lead_y:.2f} Z{self.PEN_UP_Z:.2f}"
            )
            commands2.append(
                f"G1 X{lead_x:.2f} Y{lead_y:.2f} Z{self.KNIFE_DOWN_Z:.2f}"
            )
            commands2.append(
                f"G1 X{first[0]:.2f} Y{first[1]:.2f} Z{self.KNIFE_DOWN_Z:.2f}"
            )
            commands2.extend(
                f"G1 X{x:.2f} Y{y:.2f} Z{self.KNIFE_DOWN_Z:.2f}"
                for x, y in stroke_cut_points[1:]
            )
            commands2.append(
                f"G1 X{overcut_x:.2f} Y{overcut_y:.2f} Z{self.KNIFE_DOWN_Z:.2f}"
            )
            commands2.append(
                f"G0 X{overcut_x:.2f} Y{overcut_y:.2f} Z{self.PEN_UP_Z:.2f}"
            )

        print("commands")
        print(commands2)
        commands2.append("M2")

        commands = commands1 + commands2
        return commands
