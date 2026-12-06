# Android build and setup

Open `production/android` in Android Studio. Install JDK 17 and the Android
SDK required by `app/build.gradle.kts` (compile SDK 35). The app's minimum SDK
is 28, corresponding to Android 9. The initial Gradle/SDK downloads require a
network connection.

From `production/android`, build and test with

```sh
./gradlew testDebugUnitTest lintDebug assembleDebug
```

On Windows PowerShell use `./gradlew.bat`. Debug output is under
`app/build/outputs/apk/debug/`. This source distribution includes no APK.

## Configure connections

In the tracking tab (「追跡」), enter the Pi's LAN HTTP URL and its
`TRACKER_V2_API_TOKEN`. Check the image and IDLE state before operating ARM,
ROI selection or tracking. Complete the rig's safety checks first.

In the C2PA evidence tab (「C2PA証拠」), enter the evidence server's HTTPS URL,
the read-only viewer bearer and, if Access is used, the viewer's Client ID
and Client Secret. The upload token must be kept separate.

The app encrypts stored settings using Android Keystore-backed storage.
Revoke/rotate credentials after a device is lost or compromised. UI and
physical-device behavior require testing on the intended Android device.
