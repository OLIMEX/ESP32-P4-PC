set -e
probe=$(busybox mktemp /sd0/p0/System-Test/sd-check.XXXXXX)
echo BMDS-SD-OK > "$probe"
actual=$(cat "$probe")
rm "$probe"
test "$actual" = BMDS-SD-OK
echo "SD write and read-back passed"
