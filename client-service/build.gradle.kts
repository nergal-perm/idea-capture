plugins { kotlin("jvm"); application }
kotlin { jvmToolchain(21); compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) } }
application { mainClass.set("org.ideacapture.service.MainKt") }
dependencies {
    implementation(project(":client-storage"))
    implementation("io.ktor:ktor-server-cio:3.3.1")
    implementation("io.ktor:ktor-server-content-negotiation:3.3.1")
    implementation("io.ktor:ktor-serialization-kotlinx-json:3.3.1")
    implementation("org.slf4j:slf4j-simple:2.0.17")
}

java { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }

// Separate test-process launcher; no fault controls are packaged in production.
tasks.register("faultHarnessClasspath") {
    dependsOn("testClasses")
    doLast {
        layout.buildDirectory.file("fault-classpath.txt").get().asFile.writeText(sourceSets["test"].runtimeClasspath.asPath)
    }
}
