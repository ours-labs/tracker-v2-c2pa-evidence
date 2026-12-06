# Third-party notices

The project's original code is licensed under the MIT License in LICENSE.
Third-party components retain their own copyright notices and licenses.

## Gradle Wrapper

`production/android/gradlew` and `gradlew.bat` retain their original
"Copyright 2015 the original author or authors" headers and Apache License 2.0
notices. The bundled `gradle/wrapper/gradle-wrapper.jar` is Gradle Wrapper code.
The wrapper is configured to download Gradle 8.7. The Gradle 8.7 distribution
license, including its third-party notice appendix, is reproduced in
[third-party/GRADLE-LICENSE.txt](third-party/GRADLE-LICENSE.txt).
Source: https://github.com/gradle/gradle/blob/v8.7.0/LICENSE

## Dependencies obtained during installation or build

Python packages, Android libraries, the Android SDK and build plugins are
obtained separately by pip or Gradle. Their licenses apply to those components.
This source snapshot includes no Python environment, Android SDK, installed
Gradle distribution, APK or application binary. Before distributing a built
application, inspect its resolved dependencies and include their required
notices with that distribution.
