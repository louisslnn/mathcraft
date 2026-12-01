#!/bin/bash -l
# Read-only checks, run manually in the user's authenticated Narval terminal.
set -euo pipefail
hostname
id -un
sacctmgr -n -P show assoc where user="$USER" format=Account,Cluster,QOS
sinfo -o '%P %G %l'
df -h "$HOME" "$SCRATCH"
if [[ -d "$HOME/projects/def-nikkilob" ]]; then df -h "$HOME/projects/def-nikkilob"; fi
sshare -U -u "$USER" --format=Account%22,RawUsage,FairShare
if command -v diskusage_report >/dev/null 2>&1; then
    diskusage_report
else
    printf 'Check personal/project quota with the site quota tool before staging ~138 GB of weights; df shows filesystem capacity only.\n'
fi
module load StdEnv/2023 python/3.11
python --version
