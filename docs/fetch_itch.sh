cd "$(dirname "$0")/raw"
for d in 01302019 03272019 07302019 08302019 10302019 12302019 01302020; do
  f=$d.NASDAQ_ITCH50.gz
  curl -s -f -m 60 -o $f.md5sum "https://emi.nasdaq.com/ITCH/Nasdaq%20ITCH/$f.md5sum"
  curl -f -C - --retry 5 --retry-delay 10 -sS -o $f "https://emi.nasdaq.com/ITCH/Nasdaq%20ITCH/$f" && echo "done $f" >> ../fetch.log || echo "FAIL $f" >> ../fetch.log
done
echo ALLDONE >> ../fetch.log
