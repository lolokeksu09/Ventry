plugins {
    id("com.android.application") version "8.10.1"
    id("org.jetbrains.kotlin.android") version "2.2.21"
    id("org.jetbrains.kotlin.plugin.compose") version "2.2.21"
}
android {
    namespace = "dev.ventry.admin"
    compileSdk = 35
    defaultConfig {
        applicationId = "dev.ventry.admin"
        minSdk = 26
        targetSdk = 35
        versionCode = 12
        versionName = "0.12.0-alpha.1"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }
    // Android does not use the duplicate Java 9 OSGi bundle manifest.
    packaging { resources.excludes.add("META-INF/versions/9/OSGI-INF/MANIFEST.MF") }
    buildFeatures { compose = true; buildConfig = true }
    buildTypes {
        debug { applicationIdSuffix = ".staging" }
        // Keep the installed Admin identity, but use the non-debuggable release policy.
        create("owner") {
            initWith(getByName("release"))
            applicationIdSuffix = ".staging"
            isDebuggable = false
            signingConfig = null
            matchingFallbacks += listOf("release")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}
kotlin {
    compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) }
}
dependencies {
    implementation("com.github.mwiede:jsch:2.28.8")
    val bom = platform("androidx.compose:compose-bom:2025.04.01")
    implementation(bom)
    androidTestImplementation(bom)
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.foundation:foundation")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.activity:activity-compose:1.10.1")
    implementation("androidx.lifecycle:lifecycle-viewmodel-ktx:2.8.7")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")
    testImplementation("junit:junit:4.13.2")
    androidTestImplementation("androidx.compose.ui:ui-test-junit4")
    debugImplementation("androidx.compose.ui:ui-test-manifest")
    androidTestImplementation("androidx.test:runner:1.6.2")
    androidTestImplementation("androidx.test.ext:junit:1.2.1")
}
