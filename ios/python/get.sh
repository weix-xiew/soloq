#!/bin/bash
# Gets what the iPhone app needs to run SoloQ's core: Python for iOS and the packages, for the iPhone and the simulator.
# Xcode puts them into the app with install.sh. Run it on a Mac before opening the project; it needs empty places to
# write to, so delete ios/app_packages.* first to do it again.
set -euo pipefail
cd "$(dirname "$0")/.."
release=3.14-b16
file=Python-3.14-iOS-support.b16.tar.gz
sum=6325ff19b7ec06d0d90b882903d24000ff6935f1e8936674a100c6115cca26f2

if [ ! -d Python.xcframework ]; then
  curl -sSfL -o "$file" "https://github.com/beeware/Python-Apple-support/releases/download/$release/$file"
  echo "$sum  $file" | shasum -a 256 -c -
  tar -xzf "$file" Python.xcframework
fi

for platform in iphoneos iphonesimulator; do
  target=app_packages.$platform
  python3 -m pip install --quiet --disable-pip-version-check --target "$target" --only-binary=:all: --no-compile \
    --python-version 3.14 --implementation cp --abi cp314 --abi abi3 --abi none --platform "ios_13_0_arm64_$platform" \
    -r python/requirements.txt
  rsync -a --exclude __pycache__ --exclude static --exclude desktop --exclude repository.txt ../soloq "$target/"
done
du -sh app_packages.* Python.xcframework
