# A build step of the app: copies Python and the packages into it. iOS wants every binary module as a framework of its own.
set -e
[ -d "$PROJECT_DIR/Python.xcframework" ] || { echo "error: Run ios/python/get.sh first."; exit 1; }
export EXPANDED_CODE_SIGN_IDENTITY="${EXPANDED_CODE_SIGN_IDENTITY:--}" # without a signature: one that Sideloadly replaces
source "$PROJECT_DIR/Python.xcframework/build/utils.sh"
rsync -a --exclude /bin --exclude '*.pyi' "$PROJECT_DIR/app_packages.$PLATFORM_NAME/" "$CODESIGNING_FOLDER_PATH/app_packages/"
install_python Python.xcframework
install_site_packages Python.xcframework app_packages
