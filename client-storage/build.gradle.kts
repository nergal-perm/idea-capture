plugins { kotlin("multiplatform"); id("com.android.library") }
kotlin {
    jvm { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) } }
    androidTarget { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) } }; jvmToolchain(21)
    sourceSets.commonMain.dependencies {
        api(project(":client-core"))
        implementation("androidx.sqlite:sqlite-bundled:2.6.1")
    }
}
android { namespace = "org.ideacapture.storage"; compileSdk = 35
    defaultConfig { minSdk = 23 }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
}
