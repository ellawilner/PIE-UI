import pygame
import serial
import threading
import time

from serial_sender import find_port, send_gcode_lines
from view import screens


class Game:
    def __init__(self):
        self._fps = 60
        self._resolution = (1536, 900)
        self.screens = screens.Screens(*self._resolution)
        self._serial_thread = None
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._pause_event.set()

    def start_job(self):
        if self._serial_thread is not None and self._serial_thread.is_alive():
            return

        if not self.screens.drawing_gcode:
            self.screens.job_error = "Draw a design or select a G-code drawing before starting."
            return

        self._stop_event.clear()
        self._pause_event.set()
        self.screens.started = True
        self.screens.paused = False
        self.screens.job_error = ""

        commands = list(self.screens.drawing_gcode)

        def send_job():
            arduino = None
            try:
                port = find_port(None)
                arduino = serial.Serial(port=port, baudrate=9600, timeout=1)
                time.sleep(2)
                send_gcode_lines(
                    arduino,
                    commands,
                    "current drawing",
                    0.05,
                    True,
                    self._stop_event,
                    self._pause_event,
                )
            except (serial.SerialException, InterruptedError, RuntimeError, OSError) as exc:
                if isinstance(exc, InterruptedError):
                    self.screens.job_error = "Job stopped."
                else:
                    self.screens.job_error = str(exc)
            finally:
                if arduino is not None:
                    arduino.close()
                self.screens.started = False
                self.screens.paused = False

        self._serial_thread = threading.Thread(
            target=send_job,
            name="serial-gcode-sender",
            daemon=True,
        )
        self._serial_thread.start()

    def pause_job(self):
        self._pause_event.clear()

    def resume_job(self):
        self._pause_event.set()

    def stop_job(self):
        self._stop_event.set()
        self._pause_event.set()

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
                elif result == "start_job":
                    self.start_job()
                elif result == "pause_job":
                    self.pause_job()
                elif result == "resume_job":
                    self.resume_job()
                elif result == "stop_job":
                    self.stop_job()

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

