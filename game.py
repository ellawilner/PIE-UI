
import pygame
from view import screens


class Game:
    def __init__(self):
        self._fps = 60
        self._resolution = (1536, 900)
        self.screens = screens.Screens(*self._resolution)

    def run_game(self):
        pygame.init()

        screen = pygame.display.set_mode(self._resolution)
        pygame.display.set_caption("Sticker-WHAT?")

        clock = pygame.time.Clock()
        running = True

        current_screen = "home"

        while running:
            events = pygame.event.get()

            running = not any(
                event.type == pygame.QUIT for event in events
            )

            if not running:
                break

            if current_screen == "home":
                result = self.screens.homescreen(screen, events)

                if result in ("homing", "select_design", "draw_design", "simulate"):
                    current_screen = result

                    if result == "homing":
                        self.screens.homing_started_at = pygame.time.get_ticks()
                    elif result == "simulate":
                        self.screens.start_simulation()

            elif current_screen == "homing":
                result = self.screens.homing_screen(screen, events)

                if result == "home":
                    current_screen = "home"

            elif current_screen == "select_design":
                result = self.screens.select_design_screen(screen, events)

                if result == "home":
                    print("Selected design:", self.screens.selected_design)
                    current_screen = "home"

            elif current_screen == "draw_design":
                result = self.screens.draw_screen(screen, events)

                if result == "home":
                    print("Drawing G-code:")
                    print("\n".join(self.screens.drawing_gcode))
                    current_screen = "home"

            elif current_screen == "simulate":
                result = self.screens.simulate_screen(screen, events)

                if result == "home":
                    current_screen = "home"

            pygame.display.flip()
            clock.tick(self._fps)

        pygame.quit()

