import os
import signal
import subprocess
import sys
import time

# Runs as the container's main process under tini (run.standalone.sh execs
# it), so it owns Predbat's lifetime: it restarts hass.py when it exits on
# its own, and on SIGTERM/SIGINT it passes the signal to hass.py, waits for
# it and exits instead of restarting.

# hass.py exits 0 when it reloads after a file change, so any exit nobody
# asked for is restarted, after the same 25 s as before (20 s here plus the
# 5 s the shell loop used to add)
RESTART_DELAY = 25
# A missing apps.yaml used to sleep 5 minutes, exit and be restarted 5 s later
MISSING_CONFIG_DELAY = 305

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
    global child, forwarded
    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)

    root = "/config"
    # Check if config exists, if not run locally
    if not os.path.exists(root):
        root = "./"
    config = os.path.join(root, "apps.yaml")

    print("Bootstrap Predbat", flush=True)
    while stop_signal is None:
        # run.standalone.sh copies only the image's *.py files and apps.yaml
        # into /config. On a fresh /config, hass.py finds Predbat's other
        # files missing, downloads its own release from GitHub, installs it
        # into /config and exits, and the loop below restarts it (upstream's
        # self-install path, kept on purpose). A missing apps.yaml is a setup
        # error.
        if not os.path.exists(config):
            print("Error: {} not found, cannot start Predbat, retrying in {} seconds".format(config, MISSING_CONFIG_DELAY), flush=True)
            delay_unless_stopped(MISSING_CONFIG_DELAY)
            continue

        print("Starting Predbat standalone...", flush=True)
        forwarded = False
        try:
            child = subprocess.Popen([sys.executable, "hass.py"], cwd=root)
        except OSError as e:
            # The shell loop this replaced retried a failed start too
            print("Error: could not start hass.py ({}), retrying in {} seconds".format(e, RESTART_DELAY), flush=True)
            delay_unless_stopped(RESTART_DELAY)
            continue
        # A signal that arrived while hass.py was being started
        forward_stop()
        status = child.wait()
        child = None

        if stop_signal is not None:
            code = stop_exit_code(status)
            print("Predbat stopped (status {}), exiting {}".format(status, code), flush=True)
            return code

        print("Predbat exited (status {}), restarting in {} seconds".format(status, RESTART_DELAY), flush=True)
        delay_unless_stopped(RESTART_DELAY)

    print("Stop requested, exiting", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
