import os
import signal
import subprocess
import sys
import time

# Runs as the s6 "predbat" service's process (run -> run.docker.sh -> exec
# this). It starts hass.py once: s6 restarts the service whenever this
# script exits, so there is no restart loop here (a loop would hide restarts
# from s6 and skip the service's wait for Home Assistant). On SIGTERM/SIGINT
# it passes the signal on to hass.py, waits for it and exits at once.

# Pause before handing an exit nobody asked for back to s6 (hass.py exits 0
# when it reloads after a file change), as before
RESTART_DELAY = 20
MISSING_CONFIG_DELAY = 5 * 60

stop_signal = None
child = None
forwarded = False


def forward_stop():
    """Pass the stop signal on to hass.py, once."""
    global forwarded
    if stop_signal is None or forwarded or child is None:
        return
    if child.poll() is None:
        forwarded = True
        child.send_signal(stop_signal)


def request_stop(signum, _frame):
    global stop_signal
    if stop_signal is None:
        stop_signal = signum
    forward_stop()


def delay_unless_stopped(seconds):
    deadline = time.monotonic() + seconds
    while stop_signal is None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return
        time.sleep(min(remaining, 0.2))


def stop_exit_code(status):
    """Exit code once a stop was requested: 0 when hass.py exited cleanly or
    died from the signal it was sent, else 128+signal or its own code."""
    if status == 0 or status == -stop_signal:
        return 0
    return 128 - status if status < 0 else status


def main():
    global child
    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)

    print("Bootstrap Predbat", flush=True)

    root = "/config"
    # Check if config exists, if not run locally
    if not os.path.exists(root):
        root = "./"

    # Predbat itself is baked into the image at build time (from a pinned
    # commit); nothing is downloaded at runtime. run.docker.sh copies
    # apps.yaml into place before this script runs, so a missing one is a
    # setup error.
    if not os.path.exists(os.path.join(root, "apps.yaml")):
        print("Error: {} not found, cannot start Predbat".format(os.path.join(root, "apps.yaml")), flush=True)
        print("Sleep 5 minutes before restarting", flush=True)
        delay_unless_stopped(MISSING_CONFIG_DELAY)
        return 0 if stop_signal is not None else 1

    if stop_signal is not None:
        return 0

    #
    #  UPDATED by Nic
    #
    print("Startup", flush=True)
    child = subprocess.Popen([sys.executable, "/addon/hass.py"], cwd=root)
    # A signal that arrived while hass.py was being started
    forward_stop()
    status = child.wait()

    if stop_signal is not None:
        code = stop_exit_code(status)
        print("Predbat stopped (status {}), exiting {}".format(status, code), flush=True)
        return code

    print("Shutdown (status {}), sleeping {} seconds before restarting".format(status, RESTART_DELAY), flush=True)
    delay_unless_stopped(RESTART_DELAY)
    if stop_signal is not None:
        return 0
    return 128 - status if status < 0 else status


if __name__ == "__main__":
    sys.exit(main())
