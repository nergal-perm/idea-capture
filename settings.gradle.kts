pluginManagement { repositories { google(); gradlePluginPortal(); mavenCentral() } }
dependencyResolutionManagement { repositories { google(); mavenCentral() } }
rootProject.name = "idea-capture"
include(":backend", ":contracts", ":client-core", ":client-storage", ":client-service", ":desktop")

include(":shared-ui")
