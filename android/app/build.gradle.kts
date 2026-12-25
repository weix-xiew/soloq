import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.plugin.compose")
    id("org.jetbrains.kotlin.plugin.serialization")
    id("com.chaquo.python")
}

val core = rootDir.resolve("../soloq")
val version = Regex("""__version__ = "([\d.]+)"""").find(core.resolve("__init__.py").readText())!!.groupValues[1]

/** For emulators: `-Pemulator` builds for them instead of for phones. */
val emulator = providers.gradleProperty("emulator").isPresent

/** Updates only install over a version with the same signature, so releases need the key that only the owner has. */
val key = providers.environmentVariable("SOLOQ_KEYSTORE").orNull?.takeIf { file(it).isFile }

android {
    namespace = "io.github.weixxiew.soloq"
    compileSdk { version = release(37) { minorApiLevel = 1 } }

    defaultConfig {
        applicationId = "io.github.weix_xiew.soloq"
        minSdk = 26
        targetSdk = 36
        versionName = version
        versionCode = version.split(".").fold(0) { all, part -> all * 100 + part.toInt() }
        // `-Preleases=http://…` tries an update without publishing one.
        val releases = providers.gradleProperty("releases").getOrElse("https://api.github.com/repos/weix-xiew/soloq/releases/latest")
        buildConfigField("String", "RELEASES", "\"$releases\"")
        ndk { abiFilters += if (emulator) "x86_64" else "arm64-v8a" }
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    signingConfigs {
        if (key != null) create("release") {
            storeFile = file(key)
            storePassword = System.getenv("SOLOQ_KEYSTORE_PASSWORD")
            keyAlias = "soloq"
            keyPassword = System.getenv("SOLOQ_KEYSTORE_PASSWORD")
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            signingConfig = signingConfigs.findByName("release") ?: signingConfigs.getByName("debug")
        }
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    packaging { resources.excludes += "/META-INF/{AL2.0,LGPL2.1}" }
}

/** The core without what only the computer needs. */
val copyCore = tasks.register<Sync>("copyCore") {
    from(core) {
        into("soloq")
        exclude("**/__pycache__", "static", "desktop", "repository.txt")
    }
    into(layout.buildDirectory.dir("core"))
}

chaquopy {
    defaultConfig {
        version = "3.14"
        providers.environmentVariable("SOLOQ_PYTHON").orNull?.let { buildPython(it) }
        pip { install("-r", rootDir.resolve("requirements.txt").path) }
        pyc { src = true }
    }
    sourceSets.getByName("main") { srcDir(layout.buildDirectory.dir("core").get().asFile.path) }
}

tasks.matching { it.name.endsWith("PythonSources") }.configureEach { dependsOn(copyCore) }

dependencies {
    val compose = platform("androidx.compose:compose-bom:2026.12.00")
    implementation(compose)
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended:1.7.8")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.activity:activity-compose:1.13.1")
    implementation("androidx.core:core-ktx:1.20.0")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.11.1")
    implementation("androidx.media3:media3-exoplayer:1.11.2")
    implementation("androidx.media3:media3-session:1.11.2")
    implementation("io.coil-kt.coil3:coil-compose:3.7.0")
    implementation("io.coil-kt.coil3:coil-network-okhttp:3.7.0")
    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.13.0")
    implementation("sh.calvin.reorderable:reorderable:3.1.0")
    implementation("com.journeyapps:zxing-android-embedded:4.3.0")

    testImplementation("junit:junit:4.13.2")
    androidTestImplementation(compose)
    androidTestImplementation("androidx.test.ext:junit:1.3.0")
    androidTestImplementation("androidx.test:runner:1.7.0")
    androidTestImplementation("androidx.test.uiautomator:uiautomator:2.4.1")
}
