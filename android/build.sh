#!/usr/bin/env bash
# Build PadAndro.apk tanpa Gradle: aapt2 + javac + d8 + zipalign + apksigner.
# Butuh JDK 17 dan Android SDK (platform 35 + build-tools 35) di toolchain.
# Jalur bisa diganti lewat JAVA_HOME / ANDROID_HOME.
set -euo pipefail
cd "$(dirname "$0")"

JAVA_HOME="${JAVA_HOME:-$HOME/workspace/toolchain/jdk-17.0.21.1+2}"
ANDROID_HOME="${ANDROID_HOME:-$HOME/workspace/toolchain/android-sdk}"
export PATH="$JAVA_HOME/bin:$PATH"
BT="$ANDROID_HOME/build-tools/35.0.0"
ANDROID_JAR="$ANDROID_HOME/platforms/android-35/android.jar"
ZXING="libs/zxing-core-3.5.3.jar"

if [ ! -f "$ZXING" ]; then
  mkdir -p libs
  curl -sL -o "$ZXING" https://repo1.maven.org/maven2/com/google/zxing/core/3.5.3/core-3.5.3.jar
fi

if [ "${1:-}" = "--test" ]; then
  rm -rf build/test && mkdir -p build/test
  "$JAVA_HOME/bin/javac" -encoding UTF-8 -d build/test \
    src/id/my/shapak/padandro/UrlCheck.java tests/UrlCheckTest.java
  "$JAVA_HOME/bin/java" -cp build/test UrlCheckTest
  exit 0
fi

rm -rf build && mkdir -p build/classes build/dex
"$BT/aapt2" compile --dir res -o build/res.zip
"$BT/aapt2" link -o build/unsigned.apk -I "$ANDROID_JAR" \
  --manifest AndroidManifest.xml build/res.zip

"$JAVA_HOME/bin/javac" -encoding UTF-8 -source 17 -target 17 -cp "$ANDROID_JAR:$ZXING" \
  -d build/classes src/id/my/shapak/padandro/*.java
"$BT/d8" --lib "$ANDROID_JAR" --output build/dex \
  $(find build/classes -name '*.class') "$ZXING"

cd build/dex && zip -q ../unsigned.apk classes.dex && cd ../..
"$BT/zipalign" -f 4 build/unsigned.apk build/aligned.apk

# Debug signing: kunci dibuat sekali di debug.keystore.
# APK ini buat dipakai sendiri, bukan rilis Play Store.
if [ ! -f debug.keystore ]; then
  "$JAVA_HOME/bin/keytool" -genkeypair -keystore debug.keystore \
    -storepass android -keypass android -alias padandro \
    -keyalg RSA -keysize 2048 -validity 10000 \
    -dname "CN=Pad Andro Debug, O=Shapak, C=ID" >/dev/null 2>&1
fi
"$BT/apksigner" sign --ks debug.keystore \
  --ks-pass pass:android --key-pass pass:android \
  --out ../PadAndro.apk build/aligned.apk
"$BT/apksigner" verify --verbose ../PadAndro.apk
"$BT/aapt2" dump badging ../PadAndro.apk | head -5
ls -la ../PadAndro.apk
