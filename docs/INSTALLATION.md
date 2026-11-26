# Installation

Run `scripts/setup.sh`, then `scripts/start.sh`. Open `http://127.0.0.1:7860`. The backend generates a private local API token when one does not exist. Enter it in Dashboard → Settings → API access. The script never prints the token. Use `scripts/doctor.sh` to inspect dependencies and `scripts/test.sh` to run checks. Run `scripts/stop.sh` to stop a background service started by the script. Application data belongs under `~/.local/share/devorchestrator-ai` by default.

Stop the service before backing up or restoring its SQLite data directory. Copy the whole directory to a private backup location and preserve file permissions. Never place this data in the source repository.
