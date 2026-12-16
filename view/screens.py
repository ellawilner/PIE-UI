from pathlib import Path
import math

import pygame

from view.gcode_preview import (
    GCodePreview,
    PAPER_HEIGHT_MM as GCODE_PAPER_HEIGHT_MM, 
    PAPER_WIDTH_MM as GCODE_PAPER_WIDTH_MM, 
    PREVIEW_OFFSET
)


class Screens:
    paper_scale = 0.6 #scales paper width and height to preserve limits
    NAVY = (42, 44, 50)
    IVORY = (250, 247, 238)
    LAVENDER = (187, 166, 195)
    BLUE = (107, 157, 168)
    PURPLE = (148, 92, 161)
    PINK = (198, 116, 128)
    START_GREEN = (83, 140, 96)
    PAUSE_YELLOW = (212, 171, 96)
    BACKGROUND = (247, 243, 235)
    SURFACE = (255, 252, 244)
    MUTED = (125, 126, 132)
    BORDER = (229, 222, 210)
    PAPER_WIDTH_MM = GCODE_PAPER_WIDTH_MM * paper_scale
    PAPER_HEIGHT_MM = GCODE_PAPER_HEIGHT_MM * paper_scale
    PEN_UP_Z = 0 # both pen and knife up 
    PEN_DOWN_Z = 1  
    KNIFE_DOWN_Z = 2 
    KNIFE_X_OFFSET = -43.5 # knife offet from pen (in mm)
    KNIFE_Y_OFFSET = 0 # add knife y axis if necessary
    OUTLINE_MARGIN = 3.0 # white outline around sticker, adjust if needed
    POINT_OFFSET = 55 # offsets start for knife clearance
   

    DESIGN_COLORS = (
        PURPLE, BLUE, (146, 155, 133), (193, 142, 112),
        (164, 135, 168), (123, 148, 150), (196, 162, 117), (127, 136, 169)
    )
    PRESET_DESIGNS = {
        1: ("Small Circle", Path("presets") / "preset_1_circle.gcode"),
        2: ("Snowflake", Path("presets") / "preset_2_snowflake.gcode"),
        
    }

    # area to avoid clamp (rectangles in mm)
    CLAMP_AREA = [
        (75, 30, 120, 60), # y+ x+ clamp X
    ]


    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.paused = False
        self.started = False
        self.homing_started_at = None
        self.homing_state = "idle" # states : idle, running, done, failed
        self.homing_error = ""
        self.homed = False
        self.selected_design = None
        self.strokes = []
        self.current_stroke = None
        self.is_drawing = False
        self.drawing_gcode = []
        self.cut_gcode = []
        self.gcode_preview = None
        self.job_message = ""
        self.simulation_clock = None
        self.job_error = ""
        self.preset_error = ""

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

    # HOME SCREEN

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


    def load_selected_preset(self):
        preset = self.PRESET_DESIGNS.get(self.selected_design)
        if preset is None:
            self.preset_error = "Select an available preset."
            return False

        preset_name, relative_path = preset
        preset_path = Path(__file__).resolve().parent.parent / relative_path
        try:
            commands = [
                line.strip()
                for line in preset_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            GCodePreview(commands)
        except (OSError, ValueError) as exc:
            self.preset_error = f"Could not load {preset_name}: {exc}"
            return False

        if not commands:
            self.preset_error = f"{preset_name} contains no G-code commands."
            return False

        self.drawing_gcode = commands
        self.cut_gcode = []
        self.preset_error = ""
        self.job_error = ""
        return True

    # HOMING SCREEN

    def homing_screen(self, screen, events):
        running = self.homing_state == "running"
        done = self.homing_state == "done"
        failed = self.homing_state == "failed"

        screen.fill(self.BACKGROUND)
        self.draw_header(screen)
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
            # the firmware doesn't report progress, so slide a block back and forth
            t = (pygame.time.get_ticks() % 1600) / 1600
            block = pygame.Rect(0, bar.y, 120, bar.height)
            block.x = bar.x + int((bar.width - block.width) * (1 - abs(2 * t - 1)))
            pygame.draw.rect(screen, self.PURPLE, block, border_radius=5)

        if failed and self.homing_error:
            self.text_creator(screen,self.homing_error, center, card.y + 160,
                              self.tiny_font, self.PINK)

        if self.button_creator(screen, events, "Back to Home", center, 650,
                               250, 58, self.BLUE, enabled=not running):
            return "home"
        return None
    # DESIGN SELECTION SCREEN

    def select_design_screen(self, screen, events):
        screen.fill(self.BACKGROUND)
        self.draw_header(screen)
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
                pygame.draw.circle(
                    screen, color, card.center, 60, width=5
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
                    self.preset_error = ""

        if self.button_creator(screen, events, "Confirm", center, self.height - 150,
                               250, 58, self.BLUE) and self.selected_design is not None:
            if not self.load_selected_preset():
                return None
            return "home"
        if self.preset_error:
            self.text_creator(
                screen, self.preset_error, center, self.height - 202,
                self.tiny_font, self.PINK
            )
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

    def draw_screen(self, screen, events):
        screen.fill(self.BACKGROUND)
        self.draw_header(screen)
        center = self.width // 2
        self.text_creator(screen, "Draw Your Design", center, 127, self.large_font, self.NAVY)
        self.text_creator(screen, "Click and drag on the page to draw.",
                          center, 175, self.small_font, self.MUTED)
        paper = self._drawing_paper_rect()
        pygame.draw.rect(screen, (235, 226, 211), paper.move(0, 4), border_radius=5)
        pygame.draw.rect(screen, self.SURFACE, paper, border_radius=5)
        pygame.draw.rect(screen, self.BORDER, paper, 1, border_radius=5)

        for stroke in self.strokes:
            if len(stroke) > 1:
                pygame.draw.lines(screen, self.NAVY, False, stroke, 3)
            elif stroke:
                pygame.draw.circle(screen, self.NAVY, stroke[0], 2)

        if self.button_creator(screen, events, "Reset Drawing", center - 160,
                               self.height - 100, 220, 58, self.PINK):
            self.is_drawing = False
            self.current_stroke = None
            self.drawing_gcode = []
            self.cut_gcode = []
            self.strokes = []

        if self.button_creator(screen, events, "Confirm Drawing", center + 160,
                               self.height - 100, 280, 58, self.PURPLE):
            self.is_drawing = False
            self.current_stroke = None
            self.drawing_gcode = self.convert_to_gcode(paper)
            self.save_gcode()
            return "home"

        for event in events:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and paper.collidepoint(event.pos):
                self.is_drawing = True
                self.current_stroke = [event.pos]
                self.strokes.append(self.current_stroke)
            elif event.type == pygame.MOUSEMOTION and self.is_drawing:
                if paper.collidepoint(event.pos) and event.pos != self.current_stroke[-1]:
                    self.current_stroke.append(event.pos)
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                self.is_drawing = False
                self.current_stroke = None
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
        center = self.width // 2
        self.text_creator(
            screen, "Toolhead Simulation", center, 118, self.large_font, self.NAVY
        )

        paper = self._drawing_paper_rect()
        paper.centery = self.height // 2 - 9
        pygame.draw.rect(screen, (235, 226, 211), paper.move(0, 4), border_radius=5)
        pygame.draw.rect(screen, self.SURFACE, paper, border_radius=5)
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
                    round((x - paper.left) / paper.width * self.PAPER_WIDTH_MM, 2)+self.POINT_OFFSET,
                    round((y - paper.top) / paper.height * self.PAPER_HEIGHT_MM, 2)+self.POINT_OFFSET,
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

        cut_points = [
             (
              round((x - paper.left) / paper.width * self.PAPER_WIDTH_MM),
              round((y - paper.top) / paper.height * self.PAPER_HEIGHT_MM),
             )
            for stroke in self.strokes
            for x, y in stroke
             ]
        if not cut_points: 
            return []

        x_cut = [p[0] for p in cut_points]
        y_cut = [p[1] for p in cut_points]

        # find min and max of x and y values
        center_x = (min(x_cut) + max(x_cut))/2
        center_y = (min(y_cut) + max(y_cut))/2

        # calculate outer border based on center of x and y points 
        cut_width = max(max(x_cut) - min(x_cut), 1.0)
        cut_height = max(max(y_cut) - min(y_cut), 1.0)

        # scale ratio for border size
        scale_x = (cut_width + 2 * self.OUTLINE_MARGIN) / cut_width
        scale_y = (cut_height + 2 * self.OUTLINE_MARGIN) / cut_height

        commands2 = ["G21", "G90"]

        for stroke in self.strokes:
            if not stroke:
                continue
            stroke_cut_points = []
            for x_cut, y_cut in stroke:
                mm_x = (x_cut - paper.left) / paper.width * self.PAPER_WIDTH_MM
                mm_y = (y_cut - paper.top) / paper.height * self.PAPER_HEIGHT_MM
                # scale point away from center
                new_x = center_x + (mm_x - center_x) * scale_x # mm_x - center_x is point's distance from its center. multiply this by scale to make border, then add center back to put it in correct spot
                new_y = center_y + (mm_y - center_y) * scale_y

                stroke_cut_points.append((
                    round(min(max(new_x, 0.0), self.PAPER_WIDTH_MM), 2) + self.KNIFE_X_OFFSET + self.POINT_OFFSET,
                    round(min(max(new_y, 0.0), self.PAPER_HEIGHT_MM), 2) + self.POINT_OFFSET,
                ))


            first, last = stroke_cut_points[0], stroke_cut_points[-1]
            #Sets z position for travel speeds
            #G0 = rapid speed, set to tool up
            #G1 = work speed, set tool down
            commands2.append(
                f"G0 X{first[0]:.2f} Y{first[1]:.2f} Z{self.PEN_UP_Z:.2f}"
            )
            commands2.append(
                f"G1 X{first[0]:.2f} Y{first[1]:.2f} Z{self.KNIFE_DOWN_Z:.2f}"
            )
            commands2.extend(
                f"G1 X{x:.2f} Y{y:.2f} Z{self.KNIFE_DOWN_Z:.2f}"
                for x, y in stroke_cut_points[1:]
            )
            commands2.append(
                f"G0 X{last[0]:.2f} Y{last[1]:.2f} Z{self.PEN_UP_Z:.2f}"
            )
        count = 0
        for index, command in enumerate(commands2): #cuts commandsCut list so that only the boundary(first stroke) of the drawing is cut
            if "G0" in command:
                count += 1
                if count == 2:
                    commands2 = commands2[:index]
                    break
        print("commands")
        print(commands2)    
        commands2.append("M2")
        
        commands = commands1 + commands2
        return commands
            

       
