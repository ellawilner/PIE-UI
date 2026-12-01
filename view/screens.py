import pygame


class Screens:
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
    PAPER_WIDTH_MM = 297
    PAPER_HEIGHT_MM = 210
    DESIGN_COLORS = (
        PURPLE, BLUE, (146, 155, 133), (193, 142, 112),
        (164, 135, 168), (123, 148, 150), (196, 162, 117), (127, 136, 169)
    )

    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.paused = False
        self.started = False
        self.homing_started_at = None
        self.selected_design = None
        self.strokes = []
        self.current_stroke = None
        self.is_drawing = False
        self.drawing_path = []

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
        self.text_creator(screen, "Sticker-WHAT?", 150, 36, self.medium_font, self.NAVY)

        status = "JOB PAUSED" if self.paused else (
            "JOB IN PROGRESS" if self.started else "DEVICE READY"
        )
        color = self.PURPLE if self.started else (83, 140, 96)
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

        start_card = pygame.Rect(center - 440, 342, 880, 160)
        self.draw_card(screen, start_card)
        self.text_creator(screen, "Get Started", center, start_card.y + 37,
                          self.medium_font, self.NAVY)
        actions = [
            ("Homing", center - 270, "homing"),
            ("Preset Designs", center, "select_design"),
            ("Draw Design", center + 270, "draw_design"),
        ]
        for label, x, action in actions:
            if self.button_creator(screen, events, label, x, start_card.y + 105, 220, 54, self.BLUE):
                return action

        controls = pygame.Rect(center - 440, 557, 880, 160)
        self.draw_card(screen, controls)
        self.text_creator(screen, "Job Controls", center, controls.y + 38, self.medium_font, self.NAVY)
        button_y = controls.y + 105

        if self.button_creator(
            screen, events, "In Progress..." if self.started else "Start Job",
            center - 270, button_y, 220, 54,
            self.START_GREEN if self.started else self.BLUE,
            enabled=not self.started, disabled_color=self.START_GREEN
        ):
            self.started, self.paused = True, False

        if self.button_creator(
            screen, events, "Resume Job" if self.paused else "Pause Job",
            center, button_y, 220, 54,
            self.PAUSE_YELLOW,
            enabled=self.started or self.paused
        ):
            self.paused = not self.paused

        if self.button_creator(
            screen, events, "Stop Job", center + 270, button_y,
            220, 54, self.PINK, enabled=self.started or self.paused
        ):
            self.started, self.paused = False, False
            return "stop_job"
        return None

    # HOMING SCREEN

    def homing_screen(self, screen, events):
        if self.homing_started_at is None:
            self.homing_started_at = pygame.time.get_ticks()
        elapsed = pygame.time.get_ticks() - self.homing_started_at
        done = elapsed >= 20000

        screen.fill(self.BACKGROUND)
        self.draw_header(screen)
        center = self.width // 2
        subtitle = "Your plotter is ready." if done else "The plotter is moving to its starting position."
        self.text_creator(screen, "Homing", center, 235, self.large_font, self.NAVY)
        self.text_creator(screen, subtitle, center, 300, self.small_font, self.MUTED)

        card = pygame.Rect(center - 320, 352, 640, 205)
        self.draw_card(screen, card)
        self.text_creator(screen, "Done!" if done else "Please wait...",
                          center, card.y + 58, self.medium_font,
                          self.PURPLE if done else self.NAVY)
        bar = pygame.Rect(card.x + 70, card.y + 112, card.width - 140, 10)
        pygame.draw.rect(screen, self.BORDER, bar, border_radius=5)
        fill = bar.copy()
        fill.width = max(0, int(bar.width * min(elapsed / 20000, 1)))
        if fill.width:
            pygame.draw.rect(screen, self.PURPLE, fill, border_radius=5)

        button_text = "Back to Home" if done else "Cancel"
        button_color = self.BLUE if done else self.PINK
        if self.button_creator(screen, events, button_text, center, 650, 250, 58, button_color):
            self.homing_started_at = None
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
            selected = self.selected_design == index + 1
            self.draw_card(screen, card, selected)
            pygame.draw.circle(screen, color, (card.centerx, card.y + 62), 23)
            pygame.draw.circle(screen, self.SURFACE, (card.centerx, card.y + 62), 9)
            self.text_creator(screen, "Design %d" % (index + 1),
                              card.centerx, card.y + 130, self.medium_font, self.NAVY)
            self.text_creator(screen, "PLACEHOLDER", card.centerx, card.y + 169,
                              self.tiny_font, self.MUTED)

            for event in events:
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and card.collidepoint(event.pos):
                    self.selected_design = index + 1

        if self.button_creator(screen, events, "Confirm", center, self.height - 150,
                               250, 58, self.BLUE) and self.selected_design is not None:
            return "home"
        return None

    # DRAWING SCREEN

    def draw_screen(self, screen, events):
        screen.fill(self.BACKGROUND)
        self.draw_header(screen)
        center = self.width // 2
        self.text_creator(screen, "Draw Your Design", center, 127, self.large_font, self.NAVY)
        self.text_creator(screen, "Click and drag on the page to draw.",
                          center, 175, self.small_font, self.MUTED)
        paper_width = int(0.9 * min(
            self.width - 200,
            int((self.height - 300) * self.PAPER_WIDTH_MM / self.PAPER_HEIGHT_MM)
        ))
        paper_height = int(paper_width * self.PAPER_HEIGHT_MM / self.PAPER_WIDTH_MM)
        paper = pygame.Rect(0, 0, paper_width, paper_height)
        paper.center = (center, self.height // 2 + 23)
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
            self.drawing_path = []
            self.strokes = []

        if self.button_creator(screen, events, "Confirm Drawing", center + 160,
                               self.height - 100, 280, 58, self.PURPLE):
            self.is_drawing = False
            self.current_stroke = None
            self.drawing_path = self.convert_to_vector_path(paper)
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

    # DRAWING CONVERSION

    def convert_to_vector_path(self, paper):
        path = []
        for stroke in self.strokes:
            if not stroke:
                continue
            points = [
                {
                    "x": round((x - paper.left) / paper.width * self.PAPER_WIDTH_MM, 2),
                    "y": round((y - paper.top) / paper.height * self.PAPER_HEIGHT_MM, 2),
                }
                for x, y in stroke
            ]
            first, last = points[0], points[-1]
            path.extend([
                {"x": first["x"], "y": first["y"], "z": 0},
                {"x": first["x"], "y": first["y"], "z": 1},
            ])
            path.extend({"x": point["x"], "y": point["y"], "z": 1} for point in points[1:])
            path.append({"x": last["x"], "y": last["y"], "z": 0})
        return path