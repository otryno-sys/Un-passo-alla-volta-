package com.unpassoallavolta.app

import android.app.Activity
import android.content.Context
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.drawable.ColorDrawable
import android.os.Build
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge
import androidx.core.view.WindowInsetsControllerCompat

enum class AppearanceMode(val wireValue: String) {
    AUTO("auto"),
    LIGHT("light"),
    DARK("dark");

    companion object {
        fun fromWire(value: String?): AppearanceMode {
            return entries.firstOrNull { it.wireValue == value?.lowercase()?.trim() } ?: AUTO
        }
    }
}

object AppAppearanceHelper {
    private const val PREFS_NAME = "un_passo_native_prefs"
    private const val KEY_APPEARANCE_MODE = "appearance_mode_v1"
    private const val API26_NAV_DARK_SCRIM = 0x801B1B1B.toInt()

    const val DEFAULT_LIGHT_BG_HEX = "#E6F0EC"
    const val DEFAULT_DARK_BG_HEX = "#171F1C"

    private fun prefs(context: Context) =
        context.applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    /**
     * Pure theme resolution logic (JVM unit-testable):
     * - LIGHT -> false
     * - DARK -> true
     * - AUTO -> follows system night mode
     */
    fun resolveIsDarkTheme(mode: AppearanceMode, systemNightModeActive: Boolean): Boolean {
        return when (mode) {
            AppearanceMode.LIGHT -> false
            AppearanceMode.DARK -> true
            AppearanceMode.AUTO -> systemNightModeActive
        }
    }

    /**
     * Pure helper (JVM unit-testable): light system bar backgrounds require dark icons
     * (WindowInsetsControllerCompat.isAppearanceLight* = true), and dark backgrounds require light icons.
     */
    fun shouldUseLightSystemBarAppearance(isDark: Boolean): Boolean = !isDark

    fun resolveDefaultBackgroundHex(isDark: Boolean): String =
        if (isDark) DEFAULT_DARK_BG_HEX else DEFAULT_LIGHT_BG_HEX

    fun isSystemNightMode(context: Context): Boolean {
        val uiMode = context.resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK
        return uiMode == Configuration.UI_MODE_NIGHT_YES
    }

    fun saveAppearanceMode(context: Context, mode: AppearanceMode) {
        prefs(context).edit().putString(KEY_APPEARANCE_MODE, mode.wireValue).apply()
    }

    fun loadAppearanceMode(context: Context): AppearanceMode {
        val raw = prefs(context).getString(KEY_APPEARANCE_MODE, AppearanceMode.AUTO.wireValue)
        return AppearanceMode.fromWire(raw)
    }

    fun resolveCurrentIsDark(context: Context): Boolean {
        return resolveIsDarkTheme(loadAppearanceMode(context), isSystemNightMode(context))
    }

    /**
     * Enables backward-compatible Edge-to-Edge display across API 26-36 with transparent system bars.
     * The native root container paints the theme-coordinated background behind system bar insets
     * (Single-Owner Native Insets strategy), preserving the exact visual look of all app themes.
     */
    fun enableAppEdgeToEdge(activity: ComponentActivity, isDark: Boolean) {
        try {
            val statusBarStyle = if (isDark) {
                SystemBarStyle.dark(Color.TRANSPARENT)
            } else {
                SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT)
            }
            val navigationBarStyle = if (isDark) {
                SystemBarStyle.dark(Color.TRANSPARENT)
            } else {
                // On API 26 (no light nav icons support), API26_NAV_DARK_SCRIM keeps white icons legible;
                // on API 27+ transparent bar + dark icons seamlessly reveal rootContainer background.
                SystemBarStyle.light(Color.TRANSPARENT, API26_NAV_DARK_SCRIM)
            }
            activity.enableEdgeToEdge(
                statusBarStyle = statusBarStyle,
                navigationBarStyle = navigationBarStyle
            )
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                activity.window.isNavigationBarContrastEnforced = false
            }
        } catch (_: Exception) {
        }
    }

    /**
     * Updates window backing color and light/dark system bar icons without calling deprecated
     * Window.setStatusBarColor / Window.setNavigationBarColor APIs.
     */
    fun applySystemBars(activity: Activity, colorInt: Int, isDark: Boolean) {
        try {
            val window = activity.window
            window.setBackgroundDrawable(ColorDrawable(colorInt))
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                window.isNavigationBarContrastEnforced = false
            }
            val lightBars = shouldUseLightSystemBarAppearance(isDark)
            val controller = WindowInsetsControllerCompat(window, window.decorView)
            controller.isAppearanceLightStatusBars = lightBars
            controller.isAppearanceLightNavigationBars = lightBars
        } catch (_: Exception) {
        }
    }
}
