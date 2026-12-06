plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}

// Wajib dipasok oleh konfigurasi build. Bukan secret dan bukan URL.
// Validasi juga membuat interpolasi ke literal String BuildConfig aman.
val pilunDriveRootId = providers.gradleProperty("PILUN_DRIVE_ROOT_ID").orNull
    ?: throw GradleException("Properti Gradle PILUN_DRIVE_ROOT_ID wajib diisi")

require(
    pilunDriveRootId.matches(Regex("[A-Za-z0-9_-]{1,256}")) &&
    pilunDriveRootId != "root"
) {
    "PILUN_DRIVE_ROOT_ID harus berupa ID folder PILUN, bukan URL atau alias root"
}

android {
    namespace = "id.pilun.app"
    compileSdk = 35
    buildToolsVersion = "35.0.0"

    buildFeatures {
        buildConfig = true
    }

    defaultConfig {
        applicationId = "id.pilun.app"
        minSdk = 29
        targetSdk = 35
        versionCode = 1
        versionName = "0.1.0-bukti"

        buildConfigField("String", "PILUN_DRIVE_ROOT_ID", "\"$pilunDriveRootId\"")

        ndk {
            abiFilters += listOf("arm64-v8a", "x86_64")
        }
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
    }
}

chaquopy {
    defaultConfig {
        version = "3.11"
        buildPython(providers.environmentVariable("PILUN_BUILD_PYTHON")
            .orElse("python3.11").get())
        pip {
            install("Flask==3.1.3")
            install("Werkzeug==3.1.9")
            install("MarkupSafe==3.0.3")
            install("python-docx==1.2.0")
            install("lxml==5.3.0")
            install("cryptography==42.0.8")
        }
    }
}

dependencies {
    testImplementation("junit:junit:4.13.2")
    androidTestImplementation("androidx.test:core:1.6.1")
    androidTestImplementation("androidx.test:runner:1.6.2")
    androidTestImplementation("androidx.test.ext:junit:1.2.1")
    androidTestImplementation("androidx.test.uiautomator:uiautomator:2.3.0")
}
