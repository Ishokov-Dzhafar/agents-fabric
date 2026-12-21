# Что нового в Kotlin 2.5.0

> **Русскоязычное изложение документации (не дословный полный перевод).** Технические примеры кода сохранены из предоставленного HTML.

**Дата выпуска:** 2 декабря 2026 года.

**Источник:** https://kotlinlang.org/docs/whatsnew25.html

## Обновление до Kotlin 2.5.0

Обновите IntelliJ IDEA или Android Studio до актуальной версии и укажите Kotlin `2.5.0` в скриптах сборки.

## Новые стабильные возможности

Статус Stable получили Kotlin/Wasm, улучшенные константы времени компиляции, аннотация `@IntroducedAt`, проверка неиспользуемого возвращаемого значения (по умолчанию режим `check`), деструктуризация по именам (`only-syntax`), константа `TAU`, `KCallable.container`, цель `ES2020`, DSL для npm-зависимостей и Kotlin settings plugin.

## Новые экспериментальные возможности

В Beta, Alpha или Experimental доступны экспорт Swift и импорт SwiftPM, генерация SwiftPM-пакетов, companion extensions и blocks, полные value-классы, строгая проверка сравнения структурных классов, новые функции для `Boolean`, Unicode `CodePoint`, новые механизмы сборки KMP, браузерные инструменты Wasm, архивный формат публикаций и новые настройки компилятора.

## Язык

Выпуск стабилизирует несколько языковых возможностей и вводит экспериментальные companion-расширения, companion-блоки и полные value-классы.

### Стабильные языковые возможности

Улучшенные compile-time-константы, `@IntroducedAt` для генерации перегрузок по версии, анализатор неиспользуемых результатов и деструктуризация по именам стали стабильными. `val (x, y)` продолжает разбирать по позициям, а `(val x, val y)` — по именам.

### Companion-расширения и блоки

Модификатор `companion` позволяет объявлять расширения, вызываемые через имя типа, даже если у типа нет `companion object`. Блок `companion {}` объявляет функции и свойства без создания экземпляра; на JVM генерируются статические члены без `@JvmStatic`. Экспериментальная опция: `-Xcompanion-blocks-and-extensions`; только блоки: `-Xcompanion-blocks`.

```kotlin
// Declares UnitX as a companion extension
companion val Vector.UnitX get() = Vector(1.0, 0.0)

data class Vector(val x: Double, val y: Double) {
    companion {
        // Declares Zero in a companion block
        val Zero: Vector get() = Vector(0.0, 0.0)
    }
}

fun main() {
    println(Vector.UnitX)
    // Vector(x=1.0, y=0.0)

    println(Vector.Zero)
    // Vector(x=0.0, y=0.0)
}
```

```kotlin
kotlin {
    compilerOptions {
        // Enables companion blocks and extensions
        freeCompilerArgs.add("-Xcompanion-blocks-and-extensions")

        // Enables companion blocks
        // freeCompilerArgs.add("-Xcompanion-blocks")
    }
}
```

```markup
<build>
    <plugins>
        <plugin>
            <groupId>org.jetbrains.kotlin</groupId>
            <artifactId>kotlin-maven-plugin</artifactId>
            <configuration>
                <args>
                    <!-- Enables companion blocks and extensions -->
                    <arg>-Xcompanion-blocks-and-extensions</arg>

                    <!-- Enables companion blocks only -->
                    <!-- <arg>-Xcompanion-blocks</arg> -->
                </args>
            </configuration>
        </plugin>
    </plugins>
</build>
```

### Полные value-классы

Экспериментальные `value class` теперь могут содержать несколько свойств: идентичность экземпляра несущественна, важны значения полей. Генерируются `equals()`, `hashCode()` и `toString()`, но не `componentN()` и не `copy()`. Для разбора полей используйте деструктуризацию по именам. Опция: `-Xfull-value-classes`.

```kotlin
value class Complex(val real: Double, val imaginary: Double)
```

#### Абстрактные value-классы

Полные value-классы могут быть абстрактными и задавать логику инициализации, исполняемую при создании экземпляров подклассов, в отличие от интерфейсов.

```kotlin
sealed value class OrderedInterval<T : Comparable<T>> protected constructor(
    start: T,
    end: T,
) {
    init {
        require(start <= end)
    }
}

value class IntInterval(
    val start: Int,
    val end: Int
) : OrderedInterval<Int>(start, end)
```

#### Value-объекты

`value object` представляет тип без свойств, идентичности и с единственным возможным значением. Подходит для состояний и токенов.

```kotlin
sealed interface UserResponse

value class UserFound(val user: User) : UserResponse
value object UserUnknown : UserResponse
```

#### Как включить

В Gradle или Maven добавьте аргумент компилятора `-Xfull-value-classes`. Возможность экспериментальная.

```kotlin
kotlin {
    compilerOptions {
        freeCompilerArgs.add("-Xfull-value-classes")
    }
}
```

```markup
<build>
    <plugins>
        <plugin>
            <groupId>org.jetbrains.kotlin</groupId>
            <artifactId>kotlin-maven-plugin</artifactId>
            <configuration>
                <args>
                    <arg>-Xfull-value-classes</arg>
                </args>
            </configuration>
        </plugin>
    </plugins>
</build>
```

### Улучшенная проверка равенства структурных классов

Компилятор может диагностировать сравнения, заведомо возвращающие `false` при `==` или `true` при `!=`, между data class, data object, final value class и enum class. Например, `Vector` и `Point` нельзя осмысленно сравнивать только потому, что поля совпадают. Опция: `-Xstrict-equality-for-structural-classes`.

```kotlin
data class Point(val x: Double, val y: Double) {
    companion object {
        val ZERO: Point = Point(0.0, 0.0)
    }
}

data class Vector(val x: Double, val y: Double)

fun normalize(v: Vector) {
    if (v == Point.ZERO) {
        // Diagnostic: this comparison is always false.
        // A Vector is being compared with a Point.
    }
    // ...
}
```

```kotlin
kotlin {
    compilerOptions {
        freeCompilerArgs.add("-Xstrict-equality-for-structural-classes")
    }
}
```

```markup
<build>
    <plugins>
        <plugin>
            <groupId>org.jetbrains.kotlin</groupId>
            <artifactId>kotlin-maven-plugin</artifactId>
            <configuration>
                <args>
                    <arg>-Xstrict-equality-for-structural-classes</arg>
                </args>
            </configuration>
        </plugin>
    </plugins>
</build>
```

## Стандартная библиотека

Добавлены `TAU`, экспериментальные операции с логическими значениями и API для кодовых точек Unicode.

### Математическая константа TAU

В `kotlin.math` появилась константа `TAU: Double`, равная `2 * PI` (приблизительно 6,28319). Полный оборот — `TAU` радиан; четверть оборота — `TAU / 4`.

### Функции для упрощения выражений if

`onTrue {}` выполняет блок, если Boolean равен `true`, и возвращает исходное значение. `onFalse {}` аналогично работает при `false`. `ifOrNull {}` возвращает результат блока при `true`, иначе `null`. Требуется `@OptIn(ExperimentalStdlibApi::class)` либо `-opt-in=kotlin.ExperimentalStdlibApi`.

```kotlin
@OptIn(ExperimentalStdlibApi::class)
fun main() {
    val tags = mutableSetOf("kotlin", "jvm")

    // Uses the onTrue() function to print a message when add() returns true
    val added = tags.add("wasm").onTrue {
        println("Tag added")
    }
    println(added)
    // Tag added
    // true

    // Uses the onFalse() function to print a message when remove() returns false
    val removed = tags.remove("native").onFalse {
        println("Tag not found")
    }
    println(removed)
    // Tag not found
    // false

    // Uses the ifOrNull() function to return a message when "wasm" is in tags
    val message = ifOrNull("wasm" in tags) {
        "Wasm tag is available"
    }
    println(message)
    // Wasm tag is available
}
```

### Поддержка кодовых точек Unicode

Экспериментальный `CodePoint` в `kotlin.text.unicode` хранит Unicode-кодовую точку как `Int`, в отличие от `Char`, представляющего единицу UTF-16. API позволяют перебирать и считать кодовые точки, менять регистр и редактировать текст. Смещения в строковых API по-прежнему измеряются единицами UTF-16. Требуется `ExperimentalUnicodeApi`.

## Kotlin/JVM

Добавлена поддержка байткода Java 28 и свойство `container` в рефлексии.

### Получение контейнера вызываемого элемента

`KCallable.container` позволяет узнать контейнер объявления для `KProperty` и `KFunction`. Для членов класса, интерфейса и объекта возвращается `KClass`, для top-level-объявлений — класс файла, для локальных функций и локальных делегированных свойств — `null`.

```kotlin
import kotlin.reflect.*

class Person(val name: String)

fun main() {
    val person = Person("John")
    inspect(person::name) // "Person's name is John"
}

fun inspect(p: KProperty0<*>) {
    val container = (p.container as? KClass<*>)?.simpleName?.let { "$it's " }
    println("${container ?: ""}${p.name} is ${p.get()}")
}
```

## Kotlin Multiplatform

Импорт SwiftPM перешёл в Beta. Представлены экспериментальная схема компиляции, новый формат публикации библиотек и инкрементальная компиляция общего кода для JVM/Android.

### Импорт SwiftPM — Beta

Можно подключать Swift Package Manager зависимости в KMP, включая нативные iOS SDK, например Firebase и Google Maps, и публиковать KMP-библиотеки с зависимостями от Swift-пакетов.

### Экспериментальная схема компиляции KMP

Общие source sets компилируются согласованнее с IDE: код `commonMain` не должен случайно разрешать платформенные объявления. Улучшается согласованность выбора перегрузок и вывода типов, создаётся основа для инкрементальной компиляции.

### Новый формат публикации KMP-библиотек

Артефакты платформ, кроме JVM и Android, объединяются в архив `.kar` (ZIP с дополнительным XZ-сжатием). Пример `cryptography-kotlin`: вместо 7 539 файлов и 91 МБ — 1 036 файлов и 23 МБ. Включение: `publicationFormat.set(KotlinPublicationFormat.KOTLIN_ARCHIVE)` или `kotlin.publicationFormat=KOTLIN_ARCHIVE`. Публикация экспериментальна; чтение формата поддерживается.

```kotlin
kotlin {
    publishing {
        publicationFormat.set(KotlinPublicationFormat.KOTLIN_ARCHIVE)
    }
}
```

```properties
kotlin.publicationFormat=KOTLIN_ARCHIVE
```

### Инкрементальная компиляция общего кода для JVM

При изменении общего кода KMP-модуля с JVM/Android больше не обязательно пересобирать весь модуль. Компилятор учитывает принадлежность объявлений source set и пересобирает затронутые файлы. Экспериментальный флаг: `kotlin.jvm.enableIncrementalCompilationOfCommonSources=true`.

```properties
kotlin.jvm.enableIncrementalCompilationOfCommonSources=true
```

## Kotlin/Native

Поддерживается Xcode 27; Swift export получил статус Beta, новый Gradle DSL и генерацию пакетов SwiftPM.

### Xcode 27 и изменения поддержки платформ

Поддерживается Xcode 27. `watchosArm32`, `macosX64`, `tvosX64`, `watchosX64` теперь вызывают ошибки компиляции. macOS на Intel x86_64 больше не поддерживается как хост компилятора Kotlin/Native; для сборки Apple-целей требуется Apple silicon ARM64.

### Swift export — Beta и новый Gradle DSL

Новый вход `export { swift {} }` заменяет `swiftExport {}`; `rootPackage` заменяет `flattenPackage`. Объявленные API-зависимости экспортируются автоматически; настройки зависимостей задаются через `xcodeIntegration { configure(...) {} }`. Конфигурация экспорта теперь может публиковаться и применяться потребителями.

```kotlin
// subproject/build.gradle.kts
kotlin {

    iosArm64()
    iosSimulatorArm64()

    // This configuration is used when exporting ":subproject"
    // as a dependency of ":shared"
    export {
        swift {
            // Set the root module name
            moduleName = "Subproject"

            // Set the collapse rule
            // Removes package prefix from generated Swift code
            rootPackage = "com.subproject.library"
        }
    }
}

// shared/build.gradle.kts
kotlin {

    iosArm64()
    iosSimulatorArm64()

    export {
        swift {
            // Sets the root module name
            moduleName = "Shared"

            // Sets the collapse rule
            // Removes package prefix from generated Swift code
            rootPackage = "com.example.sandbox"

            // Enables Xcode integration for this module
            xcodeIntegration {
                // Configures external module export
                configure(libs.utils) {
                    // Optional: overrides the exported module name
                    moduleName = "Utils"
                    // Optional: overrides the collapse rule of the exported dependency
                    rootPackage = "com.example.utils"
                }
            }
        }
    }

    sourceSets {
        commonMain {
            dependencies {
                // These dependencies are automatically
                // included in Swift export
                api(project(":subproject"))
                api(libs.utils)
            }
        }
    }
}
```

### Генерация SwiftPM-пакетов через Swift export

Swift export позволяет формировать Swift Package Manager-пакеты для подключения Kotlin-модулей к проектам Swift и Xcode.

## Kotlin/Wasm

Kotlin/Wasm стал стабильным; добавлены улучшения размера бинарников, поддержка браузерных приложений без webpack и DSL браузерного тестирования.

### Kotlin/Wasm стал стабильным

Бэкенд Kotlin/Wasm получил статус Stable и готов для производственного применения в поддерживаемых сценариях.

### Меньший размер бинарников suspend-лямбд

Оптимизирована генерация Wasm-кода для приостанавливаемых лямбда-выражений, что сокращает размер результата.

### Браузерные приложения без webpack

Появилась экспериментальная возможность собирать браузерные приложения Kotlin/Wasm без обязательного webpack.

```kotlin
import org.jetbrains.kotlin.gradle.ExperimentalWasmDsl
import org.jetbrains.kotlin.gradle.dsl.KotlinBrowserBundler

kotlin {
    @OptIn(ExperimentalWasmDsl::class)
    wasmJs {
        browser(bundler = KotlinBrowserBundler.NONE)
    }
}
```

### Новый DSL браузерного тестирования

Новый DSL упрощает настройку и запуск браузерных тестов для Kotlin/Wasm.

```kotlin
// build.gradle.kts
import org.jetbrains.kotlin.gradle.ExperimentalJsTestDsl
import kotlin.time.Duration.Companion.seconds

kotlin {
    wasmJs {
        browser {
            @OptIn(ExperimentalJsTestDsl::class)
            test {
                // Configures the timeout for all browser runners
                timeout = 30.seconds

                // Runs browsers in headless mode only in CI
                headless = providers
                    .environmentVariable("CI")
                    .map { it.toBoolean() }
                    .orElse(false)

                // Enables browser runners
                chromium()
                firefox()
                webkit()
            }
        }
    }
}
```

## Kotlin/JS

Добавлены ES2020, DSL npm-зависимостей, обновления Node.js, TypeScript-генерации и дополнительные проверки компилятора.

### Новая цель ES2020

Kotlin/JS теперь поддерживает генерацию JavaScript с целевым уровнем ES2020.

```kotlin
kotlin {
    js {
        compilerOptions {
            target.set("es2020")
        }
    }
}
```

### Новый DSL npm-зависимостей

Объявление npm-зависимостей в Gradle стало удобнее благодаря новому DSL.

```kotlin
kotlin {
    sourceSets {
        jsMain.dependencies {
            // Goes to dependencies in package.json
            npm("lodash", "^4.17.21")
            // Goes to devDependencies in package.json
            npmDev("webpack-bundle-analyzer", "^4.10.2")
        }
    }
}
```

```kotlin
kotlin {
    sourceSets {
        jsMain {
            dependencies {
                npm("my-design-system", file("local-packages/my-design-system"))
                npmDev("webpack-bundle-analyzer", providers.gradleProperty("bundleAnalyzerVersion"))
            }
        }
    }
}
```

### Новая версия Node.js по умолчанию

Обновлена версия Node.js, используемая Kotlin/JS по умолчанию.

### Новая установка Node.js toolchain

Добавлен новый механизм подготовки инструментальной цепочки Node.js для Kotlin/JS.

#### Включение Node.js toolchain

Для новой схемы подготовки Node.js используются настройки Gradle, приведённые в примерах исходной документации.

```kotlin
import org.jetbrains.kotlin.gradle.ExperimentalNodeJsToolchainDsl

plugins {
    id("org.jetbrains.kotlin.ecosystem") version "2.5.0"
}

@OptIn(ExperimentalNodeJsToolchainDsl::class)
kotlin {
    toolchainManagement {
        nodeJs {
            toolchainService { } // enables the default download-based service
        }
    }
}
```

```kotlin
import org.jetbrains.kotlin.gradle.ExperimentalNodeJsToolchainDsl

@OptIn(ExperimentalNodeJsToolchainDsl::class)
kotlin {
    toolchainManagement {
        nodeJs {
            toolchainService {
                downloadBaseUrl = "https://my.mirror.example.com/nodejs/dist"
            }
        }
    }
}
```

```kotlin
import org.jetbrains.kotlin.gradle.ExperimentalNodeJsToolchainDsl
import org.jetbrains.kotlin.gradle.dsl.toolchain.nodejs.PreInstalledNodeJsToolchainService

@OptIn(ExperimentalNodeJsToolchainDsl::class)
kotlin {
    toolchainManagement {
        nodeJs {
            toolchainService(PreInstalledNodeJsToolchainService::class) {
                nodeJsExecutable = "/usr/local/bin/node"
            }
        }
    }
}
```

#### Выбор версии Node.js

Версию Node.js можно задавать через настройки инструментальной цепочки.

```properties
kotlin.defaultNodeJsVersion=24.22.1
```

### Диагностика реализации suspend-функциональных интерфейсов

Добавлена диагностика компилятора для реализаций интерфейсов приостанавливаемых функций.

```kotlin
class BackgroundTask : suspend () -> Unit {
    override suspend fun invoke() {
        println("Running")
    }
}
```

```kotlin
suspend fun execute(task: suspend () -> Unit) {
    // Throws TypeError: task is not a function
    task()
}

suspend fun main() {
    // Upcasts BackgroundTask to suspend () -> Unit
    execute(BackgroundTask())
}
```

```kotlin
suspend fun main() {
    val task = BackgroundTask()
    task.invoke()  // Works correctly
    task()         // Works correctly
}
```

```kotlin
@Suppress("IMPLEMENTING_SUSPEND_FUNCTION_INTERFACE")
class BackgroundTask : suspend () -> Unit {
    override suspend fun invoke() {
        println("Running")
    }
}
```

### Новая схема генерации TypeScript

Изменена схема экспорта Kotlin-объявлений в TypeScript.

```properties
kotlin.js.generateRichTypeScriptDeclarations=false
```

#### Экспорт псевдонимов типов в TypeScript

Поддерживается экспорт Kotlin `typealias` в TypeScript-объявления.

```kotlin
// Kotlin
@JsExport
class Product(val id: String, val title: String)

@JsExport
typealias Catalog = Array<Product>

@JsExport
fun firstProduct(catalog: Catalog): Product = catalog.first()
```

```ts
// TypeScript
declare type Catalog = Array<Product>;
declare function firstProduct(catalog: Catalog): Product;
```

#### Экспорт KDoc в объявления TypeScript

Комментарии KDoc могут попадать в сгенерированные файлы деклараций TypeScript.

```kotlin
kotlin {
    js {
        compilations.all {
            compileTaskProvider.configure {
                compilerOptions {
                    freeCompilerArgs.add("-Xexport-kdoc")
                }
            }
        }
    }
}
```

```kotlin
// Kotlin
/**
* Calculates the total price of the given products.
*
* @param products The products to sum up.
* @return The total price in cents.
*/
@JsExport
fun totalPrice(products: Array<Product>): Int = products.sumOf { it.price }
```

```ts
// TypeScript
/**
* Calculates the total price of the given products.
*
* @param products The products to sum up.
* @return The total price in cents.
*/
declare function totalPrice(products: Array<Product>): number;
```

### Приведение к гарантированно non-null типам

Улучшена поддержка приведения к типам, для которых исключён `null`.

```kotlin
fun <T> castToNonNull(value: T) = value as (T & Any)

fun main() {
    // Throws NullPointerException
    castToNonNull<String?>(null)
}
```

### Экспорт типов как TypeScript unknown

Для некоторых Kotlin-типов при генерации TypeScript применяется `unknown`.

```kotlin
kotlin {
    js {
        compilerOptions {
            freeCompilerArgs.add("-Xdts-use-unknown-instead-any")
        }
    }
}
```

```kotlin
// Kotlin
@JsExport
fun parseConfig(raw: dynamic): Any = raw
```

```ts
// TypeScript
declare function parseConfig(raw: unknown): NonNullable<unknown>;
```

### Проверка целочисленного деления на ноль

Улучшена проверка деления целых чисел на ноль в Kotlin/JS.

```kotlin
kotlin {
    js {
        compilerOptions {
            freeCompilerArgs.add("-Xinteger-division-check")
        }
    }
}
```

## Gradle

Повышена минимальная версия Android Gradle Plugin, появился Kotlin settings plugin и новые DSL-свойства проверки неиспользуемых результатов.

### Минимальная версия AGP — 8.8.2

Минимальная поддерживаемая версия Android Gradle Plugin повышена до `8.8.2`.

### Новый Kotlin settings plugin

Новый Gradle-плагин настроек Kotlin получил стабильный статус.

```kotlin
plugins {
    id("org.jetbrains.kotlin.ecosystem") version "2.5.0"
}
```

```groovy
plugins {
    id('org.jetbrains.kotlin.ecosystem') version '2.5.0'
}
```

### Новые DSL-свойства проверки неиспользуемого результата

Добавлены DSL-настройки для управления проверкой игнорируемых возвращаемых значений.

```kotlin
import org.jetbrains.kotlin.gradle.ExperimentalKotlinGradlePluginApi
import org.jetbrains.kotlin.gradle.dsl.ReturnValueCheckerMode

@OptIn(ExperimentalKotlinGradlePluginApi::class)
kotlin {
    // Uses full mode for main source sets
    returnValueCheckerMode = ReturnValueCheckerMode.Full

    // Disables the checker for non-main source sets
    returnValueCheckerModeForTests = ReturnValueCheckerMode.Disabled
}
```

## Build Tools API

Изменены значения по умолчанию для поддерживаемых платформ и время жизни кешей компилятора.

### Kotlin/JS, Kotlin/Wasm и metadata включены по умолчанию

Соответствующие возможности Build Tools API теперь включены по умолчанию.

```properties
kotlin.wasm.runViaBuildToolsApi=false
kotlin.js.runViaBuildToolsApi=false
kotlin.metadata.runViaBuildToolsApi=false
```

### Кеши компилятора живут всю сессию сборки

Кеши компилятора сохраняются на протяжении всей сессии сборки, что позволяет эффективнее повторно использовать данные.

## Компилятор Kotlin

Улучшена согласованность межмодульного inline при сборке klib, представлен индекс ссылок и оптимизирован вывод типов.

### Согласованный межмодульный inline при сборке klib

Поведение встраивания функций между модулями при компиляции `klib` стало более предсказуемым.

```bash
-Xklib-ir-inliner=disabled
```

### Индекс ссылок компилятора для Gradle и Maven

Представлен индекс ссылок компилятора для проектов Gradle и Maven.

### Ускоренный вывод типов

Оптимизирована производительность механизма вывода типов.

## Плагины компилятора

Обновлены интеграции Lombok и kapt.

### Lombok: улучшенная поддержка Kotlin-классов

Расширена поддержка Kotlin-классов в плагине Lombok.

```kotlin
import lombok.AccessLevel
import lombok.EqualsAndHashCode
import lombok.NoArgsConstructor
import lombok.extern.slf4j.Slf4j

@Slf4j(access = AccessLevel.PROTECTED)
@NoArgsConstructor(staticName = "empty", force = true)
@EqualsAndHashCode
open class Message(val id: Int?, val text: String) {
    fun logCreation() {
        log.info("Message $id: $text")
    }
}
```

### kapt: новая схема генерации Java-заглушек

Представлен новый механизм генерации Java stubs для kapt.

```kotlin
import org.jetbrains.kotlin.gradle.dsl.KaptStubGenerationScheme

kapt {
    stubGenerationScheme = KaptStubGenerationScheme.DIRECT
}
```

```markup
<configuration>
    <stubGenerationScheme>direct</stubGenerationScheme>
</configuration>
```

```bash
-Kapt-stub-generation-scheme=direct
```

## Несовместимые изменения и устаревшие возможности

Выпуск содержит изменения совместимости и этапы удаления устаревших возможностей. Перед обновлением проверьте ограничения версий Gradle/AGP, поддерживаемые Native-цели и диагностику компилятора.

## Исправления уязвимостей

В документации перечислены исправления проблем безопасности.

## Обновления документации

Обновлены справочные материалы и руководства Kotlin.
