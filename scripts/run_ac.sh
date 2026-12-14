cd "$(dirname "$0")/.."
SPLIT=$1
if [ "$SPLIT" = dev ]; then DAYS="01302019 03272019"; else DAYS="07302019 08302019 10302019 12302019 01302020"; fi
mkdir -p results/ac_$SPLIT
for d in $DAYS; do for s in AAPL MSFT INTC AMZN GOOGL; do echo "$d $s"; done; done | xargs -P ${2:-4} -L 1 sh -c ".venv/Scripts/python -u scripts/15_ac_replay.py --day \$0 --symbol \$1 --out results/ac_$SPLIT/\$0_\$1.json > logs/ac_$SPLIT_\$0_\$1.log 2>&1"
echo ALLDONE > logs/ac_${SPLIT}_done.flag
