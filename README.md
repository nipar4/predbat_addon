I thought I should create my own fork to log the changes and files needed to run the docker images for predbat_addon, so here it is:

# Predbat Home Assistant Add-on (Docker)

This Git repository provides the foundation for creating and modifying the Predbat addon for Docker.  
The builds are hosted on Docker Hub, available for anyone and are created using the appropriate `dockerfile.OS` for each distribution.

---

## Available Builds and Linux Distributions

The following options are available:  
- **Noble**: A standard version closely aligned with the Predbat addon for Home Assistant.  
- **Alpine** and **Slim**: Lightweight versions optimized to reduce size.

---

## Key Notes

- Modifications are limited to the run and startup scripts, which serve as a transport mechanism for running the Predbat application.  
- The core application files remain unaltered.  
- Any Predbat-related issues should be reported in the [[Predbat GitHub repository](https://github.com/springfall2008/batpred)].

---

## Installation

You can run each build either as a self-contained Docker container or with mounted bind points for easy access to configuration files and logs.  

By default, the container operates in the root Docker context. This can be customized during installation by specifying the `predbat` user within the command or the Docker Compose file.

---

### Command-Line Installation with Mount Points

```bash
docker run -d --name predbat \
  --stop-timeout 30 \
  -v /path/to/local/config:/config \
  -v /etc/localtime:/etc/localtime \
  nipar44/predbat_addon:tag
```

## Steps:

1. Replace /path/to/local/config with the full path to your local configuration directory.
2. Replace tag with the desired version of the image (e.g., alpine-latest or noble).

## Docker Compose
For a more structured and easily repeatable setup, use a docker-compose.yml file.

```yaml
services:
  predbat:
    container_name: predbat
    image: nipar44/predbat_addon:tag
    restart: unless-stopped
    stop_grace_period: 30s
    ports:
      - 5052:5052
    user: predbat
    volumes:
      - /path/to/local/config:/config:rw
      - /etc/localtime:/etc/localtime:ro
```
See Steps above for required modifications

## Stopping the container

On `docker stop` (SIGTERM), the container passes the signal on to Predbat and exits 0 once it has stopped. A Predbat
version with graceful shutdown (springfall2008/batpred#6427) then stops its components, giving them up to 8 seconds
in all, and exits 1 if any were still running at that point. The noble image passes that 1 on as its own exit code;
on alpine/slim, s6-overlay reports 0 and the overrun shows only in predbat.log ("Threads still running").

Give the container more than those 8 seconds to stop. Docker's default of 10 seconds is just enough for a normal stop,
but a stop that arrives while Predbat is calculating a plan waits for the plan to finish first. Use `--stop-timeout 30`
(`docker run`), `stop_grace_period: 30s` (Compose) or `docker stop -t 30`. With Podman, use `--stop-timeout 30` or
a Quadlet `StopTimeout=30`, and keep the systemd unit's `TimeoutStopSec` above it.

## Advanced Configuration

For both the Slim and Alpine based images there are now additional environment variables that can be set to allow the docker image to monitor Home Assistant and if needed restart predbat

The following variables can be defined
    
```yaml    
environment:	
      WAIT_FOR_HA_HOST: IPADDRESS ##Home Assistant IPADDRESS
      WAIT_FOR_HA_PORT: PORT ##Home Assistant PORT
      WAIT_FOR_HA_INTERVAL: ##Interval between tests, default 10
      WAIT_FOR_HA_MAX_FAILS: ##Number of failures before predbat restarts, default 3
```

If either of the Home assistant ipaddress or the home assistant port are not set then this functionality is disabled

