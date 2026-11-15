plugins {
    kotlin("multiplatform") version "2.2.20" apply false
    kotlin("jvm") version "2.2.20" apply false
    kotlin("plugin.serialization") version "2.2.20" apply false
    kotlin("plugin.compose") version "2.2.20" apply false
    id("com.android.library") version "8.11.1" apply false
    id("org.jetbrains.compose") version "1.9.3" apply false
}
allprojects {
    group = "org.ideacapture"
    version = "0.1.0"
    dependencyLocking { lockAllConfigurations() }
}
