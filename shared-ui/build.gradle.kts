plugins { kotlin("multiplatform"); kotlin("plugin.compose"); id("org.jetbrains.compose"); id("com.android.library") }
kotlin {
    jvm { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) } }
    androidTarget { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) } }
    jvmToolchain(21)
    sourceSets.commonMain.dependencies { api(project(":contracts")); implementation(compose.material); implementation(compose.foundation); implementation(compose.runtime) }
}
android { namespace = "org.ideacapture.ui"; compileSdk = 35
    defaultConfig { minSdk = 23 }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
}
