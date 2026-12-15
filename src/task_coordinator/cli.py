"""Minimal entry point; no external side effects in the initial milestone."""
import argparse


def main() -> None:
    """Expose the installed CLI while provider adapters are developed."""
    parser = argparse.ArgumentParser(description="Task Coordinator")
    parser.add_argument("--version", action="version", version="%(prog)s 0.1.0")
    parser.parse_args()
    print("Task Coordinator: initial read-only foundation")


if __name__ == "__main__":
    main()
