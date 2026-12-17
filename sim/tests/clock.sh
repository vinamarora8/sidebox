# The clock: scenes. Run by tools/check.sh

screenshot minute "3:34 -> 3:35, only the last digit is rolling in" \
    --time 2026-12-14T15:34:59 --wait 550
screenshot hour "9:59 -> 10:00, every digit is rolling in" --time 2026-12-14T09:59:59 --wait 550
