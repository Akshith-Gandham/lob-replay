cd "$(dirname "$0")/.."
OUT=${1:-results}
: > logs/jobs_recon.txt
for d in 01302019 03272019; do for s in AAPL MSFT INTC AMZN GOOGL; do echo "$d $s dev" >> logs/jobs_recon.txt; done; done
for d in 07302019 08302019 10302019 12302019 01302020; do for s in AAPL MSFT INTC AMZN GOOGL; do echo "$d $s test" >> logs/jobs_recon.txt; done; done
mkdir -p $OUT/dev $OUT/test
cat logs/jobs_recon.txt | xargs -P 10 -L 1 sh -c ".venv/Scripts/python -u scripts/03_reconcile.py --day \$0 --symbol \$1 --out $OUT/\$2/recon_\$0_\$1.json > logs/recon_\$0_\$1.log 2>&1"
echo ALLDONE > logs/recon_done.flag
