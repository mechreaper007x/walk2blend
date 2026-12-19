"""Read-only live terminal progress bar tailer for colab_runner.py logs."""
import argparse
import os
import re
import sys
import time

PAT = re.compile(
    r"\[FRAME\]\s+(\d+)/(\d+)\s*\|\s*last=([\d.]+)s\s*\|\s*avg=([\d.]+)s/f\s*\|\s*elapsed=([\d.]+)m\s*\|\s*eta=([\d.]+)m"
)
BAR_W = 24


def draw(cur, tot, avg, el, eta, status=""):
    pct = 100.0 * cur / tot if tot else 0.0
    filled = int(round(BAR_W * cur / tot)) if tot else 0
    bar = "█" * filled + "░" * (BAR_W - filled)
    tail = f" | {status}" if status else ""
    line = f"\r[{bar}] {pct:5.1f}%  ({cur}/{tot} frames | {avg:.2f}s/f | {el:.1f}m elapsed | ETA {eta:.1f}m){tail}"
    sys.stdout.write(line.ljust(112))
    sys.stdout.flush()


def main():
    ap = argparse.ArgumentParser(description="Show live ASCII progress bar from a render task log")
    ap.add_argument("log_path", help="Path to task log file")
    args = ap.parse_args()

    last_state = None
    try:
        while True:
            if os.path.exists(args.log_path):
                with open(args.log_path, "r", encoding="utf-8", errors="ignore") as f:
                    text = f.read()
                matches = PAT.findall(text)
                if matches:
                    cur, tot, _last, avg, el, eta = matches[-1]
                    state = (int(cur), int(tot), float(avg), float(el), float(eta))
                    if state != last_state:
                        last_state = state
                        draw(*state)
                if "[MP4_READY]" in text:
                    tot = last_state[1] if last_state else 1028
                    avg = last_state[2] if last_state else 0.0
                    el = last_state[3] if last_state else 0.0
                    draw(tot, tot, avg, el, 0.0, "MP4 READY!")
                    print("\nDone! Server-side MP4 is ready.")
                    break
                if "Connection was lost" in text:
                    print(f"\nNote: Colab websocket dropped — check VM via colab_wait_fetch.py ({os.path.basename(args.log_path)}).")
                    break
                if "RuntimeError" in text or "Traceback" in text:
                    print(f"\nError detected in {os.path.basename(args.log_path)}.")
                    break
            time.sleep(2.0)
    except KeyboardInterrupt:
        print("\nStopped watching (remote render keeps running).")


if __name__ == "__main__":
    main()
