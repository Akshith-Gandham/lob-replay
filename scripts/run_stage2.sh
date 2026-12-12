cd "$(dirname "$0")/.."
SPLIT=$1
JOBS=logs/jobs_$SPLIT
OUT=results/stage2_$SPLIT
mkdir -p $OUT
ls $JOBS/*.txt | xargs -P ${2:-10} -I{} sh -c 'b=$(basename {} .txt); d=${b%%_*}; s=${b##*_}; .venv/Scripts/python -u scripts/07_stage2.py --day $d --symbol $s --jobs {} --out '$OUT'/$b.json > logs/stage2_'$SPLIT'_$b.log 2>&1'
echo ALLDONE > logs/stage2_${SPLIT}_done.flag
