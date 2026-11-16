plugins { kotlin("jvm"); kotlin("plugin.compose"); id("org.jetbrains.compose") }
kotlin { jvmToolchain(21); compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) } }
dependencies {
    implementation(project(":client-service"))
    implementation(project(":backend"))
    implementation(project(":contracts"))
    implementation(project(":shared-ui"))
    implementation(compose.desktop.currentOs)
    implementation(compose.material)
    testImplementation(compose.desktop.uiTestJUnit4)
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-swing:1.10.2")
}
compose.desktop { application {
    mainClass = "org.ideacapture.desktop.MainKt"
    nativeDistributions {
        packageName = "IdeaCapture"
        packageVersion = "0.1.0"
        includeAllModules = true
    }
} }

java { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }

afterEvaluate {
    providers.gradleProperty("ideaCapture.packagingJavaHome").orNull?.let { packagingHome ->
        tasks.withType<org.jetbrains.compose.desktop.application.tasks.AbstractJPackageTask>().configureEach {
            javaHome.set(packagingHome)
            inputs.property("ideaCapture.packagingJavaHome", packagingHome)
        }
    }
}

tasks.register("formHarnessClasspath") { dependsOn("testClasses"); doLast { file("build/form-classpath.txt").writeText(sourceSets["test"].runtimeClasspath.asPath) } }
