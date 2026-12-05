# 300 PILUN Android — pembuktian mesin

Proyek ini memaketkan Kotlin, WebView, Python 3.11, dan Flask dalam satu
APK debug. Halaman `/bukti` berasal dari mesin loopback per proses.
Ini belum aplikasi PILUN lengkap dan bukan APK distribusi.

Build: JDK 17, Gradle Wrapper 8.7, Android SDK Platform 35,
Build Tools 35.0.0, serta Python host 3.11 dengan pip.
Tetapkan `JAVA_HOME`, `ANDROID_HOME`, dan `PILUN_BUILD_PYTHON`.
Isi `local.properties` dengan `sdk.dir` mesin build; jangan commit.

Dari folder ini jalankan `./gradlew :app:assembleDebug`.
Periksa hasil dengan `python3 tests/test_apk_debug.py -v` setelah
`APKANALYZER` menunjuk executable apkanalyzer dari SDK.

`:app:assembleDebugAndroidTest` membangun APK tes, bukan menjalankannya.
`:app:connectedDebugAndroidTest` membutuhkan perangkat atau emulator.
Uji API 29 dan HP ARM64 tetap diperlukan sebelum menyatakan runtime lulus.
