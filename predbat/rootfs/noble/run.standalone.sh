#!/bin/sh

# tini is PID 1 and passes SIGTERM/SIGINT to this script. Until it execs
# startup.py, a stop ends the script cleanly with exit 0.
sleep_pid=
stop() {
    if [ -n "$sleep_pid" ]; then
        kill -TERM "$sleep_pid" 2>/dev/null || :
        wait "$sleep_pid" 2>/dev/null || :
    fi
    exit 0
}
trap stop TERM INT

# Copy program files to /config
if [ -z "$(ls -A /config)" ]; then
    echo "/config directory is empty, copying files"
    cp -v /addon/*.py /addon/apps.yaml /config/
else
    #Check for missing python files
    if [ ! -f /config/hass.py ] || [ ! -f /config/startup.py ] || [ ! -f /config/download.py ] || [ ! -f /config/predbat.py ]; then
    echo "files are missing, copying program files"
    cp -vn /addon/*.py /addon/apps.yaml /config/
    else    
        echo "All files OK"
    fi
fi

# Search for "template: True" in apps.yaml
while true
do
    if grep -q "^[^#]*template: true" /config/apps.yaml; then
        echo "#################################################"
        echo "Please Update apps.yaml"
        echo "Once updated please delete line 13 'template: True'"
        echo "#################################################"
        # In the background with wait, so the trap runs during the sleep
        sleep 30 &
        sleep_pid=$!
        wait "$sleep_pid"
        sleep_pid=
    else
        echo "modified apps.yaml present"
        break
    fi
done

# Predbat's web login is off unless apps.yaml sets web_username/web_password:
# say so, without printing any values. Predbat's own code is unchanged.
if ! grep -Eq '^[[:space:]]*web_(username|password):[[:space:]]*[^[:space:]#]' /config/apps.yaml; then
    echo "#################################################"
    echo "WARNING: the Predbat web interface (port 5052) has no login."
    echo "Anyone who can reach the port can change Predbat's settings."
    echo "Set web_username and web_password in apps.yaml, see"
    echo "https://springfall2008.github.io/batpred/apps-yaml/#web-interface"
    echo "#################################################"
fi

# Start Predbat. startup.py restarts hass.py when it exits on its own and
# stops it on SIGTERM/SIGINT. Run the image's copy: an older startup.py in
# /config is never refreshed, because the copy above uses cp -n.
exec python3 /addon/startup.py
