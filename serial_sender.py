import argparse
import time
import threading
from pathlib import Path
from typing import Iterable

import serial
from serial.tools import list_ports

DEFAULT_GCODE_FILE = Path(__file__).resolve().parent / "drawing.gcode"
ACK_IDLE_TIMEOUT = 5


def find_port(requested_port: str | None) -> str:
    if requested_port:
        return requested_port

    ports = [port.device for port in list_ports.comports()]
    if len(ports) == 1:
        return ports[0]
    if not ports:
        raise RuntimeError(
            "No serial ports were found. Connect the Arduino and try again."
        )
    raise RuntimeError(
        "Multiple serial ports were found. Specify one with --port "
        "(for example, --port COM3)."
    )


def send_command(
    arduino: serial.Serial,
    command: str,
    line_delay: float,
    wait_for_ack: bool,
    stop_event: threading.Event | None = None,
) -> None:
    if stop_event and stop_event.is_set():
        raise InterruptedError("G-code sending stopped.")

    arduino.write((command.strip() + "\n").encode("utf-8"))
    arduino.flush()

    deadline = time.monotonic() + line_delay
    while time.monotonic() < deadline:
        if stop_event and stop_event.is_set():
            raise InterruptedError("G-code sending stopped.")
        time.sleep(min(0.01, deadline - time.monotonic()))

    if not wait_for_ack:
        return

    deadline = time.monotonic() + ACK_IDLE_TIMEOUT
    while time.monotonic() < deadline:
        response = arduino.readline().decode("utf-8", errors="replace").strip()
        if response:
            if response.lower().startswith("error:"):
                raise RuntimeError(f"Arduino rejected {command}: {response}")
            deadline = time.monotonic() + ACK_IDLE_TIMEOUT
            if response.lower() != "busy":
                print(f"Arduino says: {response}")
        if response.lower() == "ok" or response.lower().startswith("ok "):
            return
    raise TimeoutError(f"Timed out waiting for acknowledgement after: {command}")


def send_gcode(
    arduino: serial.Serial,
    gcode_file: Path,
    line_delay: float,
    wait_for_ack: bool,
    stop_event: threading.Event | None = None,
    pause_event: threading.Event | None = None,
) -> None:
    send_gcode_lines(
        arduino,
        gcode_file.read_text(encoding="utf-8").splitlines(),
        gcode_file.name,
        line_delay,
        wait_for_ack,
        stop_event,
        pause_event,
    )


def send_gcode_lines(
    arduino: serial.Serial,
    commands: Iterable[str],
    source_name: str,
    line_delay: float,
    wait_for_ack: bool,
    stop_event: threading.Event | None = None,
    pause_event: threading.Event | None = None,
) -> None:
    commands = [command.strip() for command in commands if command.strip()]
    if not commands:
        raise RuntimeError(f"No G-code was found in {source_name}")

    print(f"Sending {len(commands)} lines from {source_name}...")
    for line_number, command in enumerate(commands, start=1):
        if stop_event and stop_event.is_set():
            raise InterruptedError("G-code sending stopped.")
        if pause_event:
            while not pause_event.is_set():
                if stop_event and stop_event.is_set():
                    raise InterruptedError("G-code sending stopped.")
                time.sleep(0.01)
        try:
            send_command(
                arduino,
                command,
                line_delay,
                wait_for_ack,
                stop_event,
            )
        except TimeoutError as exc:
            raise TimeoutError(f"Line {line_number}: {exc}") from exc
    print("G-code sent.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Send G-code to an Arduino.")
    parser.add_argument("--port", help="Serial port (for example, COM3)")
    parser.add_argument("--baudrate", type=int, default=9600)
    parser.add_argument(
        "--file",
        type=Path,
        default=DEFAULT_GCODE_FILE,
        help=f"G-code file to send (default: {DEFAULT_GCODE_FILE.name})",
    )
    parser.add_argument(
        "--line-delay",
        type=float,
        default=0.05,
        help="Delay between lines in seconds (default: 0.05)",
    )
    acknowledgement = parser.add_mutually_exclusive_group()
    acknowledgement.add_argument(
        "--wait-for-ack",
        dest="wait_for_ack",
        action="store_true",
        help="Wait for an 'ok' response after each line (default)",
    )
    acknowledgement.add_argument(
        "--no-wait-for-ack",
        dest="wait_for_ack",
        action="store_false",
        help="Do not wait for an acknowledgement after each line",
    )
    parser.set_defaults(wait_for_ack=True)
    parser.add_argument(
        "--timeout",
        type=float,
        default=1,
        help="Serial read timeout in seconds (default: 1)",
    )
    args = parser.parse_args()

    gcode_file = args.file.resolve()
    if not gcode_file.is_file():
        raise SystemExit(f"G-code file not found: {gcode_file}")
    if args.line_delay < 0:
        raise SystemExit("--line-delay cannot be negative")

    port = find_port(args.port)
    print(f"Connecting to {port} at {args.baudrate} baud...")

    try:
        with serial.Serial(
            port=port,
            baudrate=args.baudrate,
            timeout=args.timeout,
        ) as arduino:
            time.sleep(2)
            send_gcode(
                arduino,
                gcode_file,
                args.line_delay,
                args.wait_for_ack,
            )
    except (serial.SerialException, TimeoutError, RuntimeError, OSError) as exc:
        raise SystemExit(f"Could not open or communicate with {port}: {exc}") from exc


if __name__ == "__main__":
    main()
