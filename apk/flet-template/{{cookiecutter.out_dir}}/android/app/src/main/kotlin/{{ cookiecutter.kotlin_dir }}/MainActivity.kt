package {{ cookiecutter.org_name_2 }}.{{ cookiecutter.package_name }}

import android.graphics.Color
import android.os.Build
import android.os.Bundle
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsControllerCompat
import io.flutter.embedding.android.FlutterFragmentActivity

class MainActivity : FlutterFragmentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // 在 Android 14 及以下也开启 edge-to-edge（Android 15+ 对 targetSdk 35+ 默认强制），
        // 让 Flutter 内容可以绘制到状态栏和导航栏后方，避免系统留下顶部/底部色块或边框。
        WindowCompat.setDecorFitsSystemWindows(window, false)
        // 系统栏自身透明，由应用页面背景/深色标题栏自然铺满；关闭系统自动对比度遮罩，
        // 防止部分 ROM 在浅色底部或深色顶部额外叠一层半透明遮罩造成色差。
        window.statusBarColor = Color.TRANSPARENT
        window.navigationBarColor = Color.TRANSPARENT
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            window.isNavigationBarContrastEnforced = false
        }
        // 与页面配色保持一致：顶部深色标题栏配浅色状态栏图标，底部浅色应用背景配深色导航栏图标，
        // 保证在亮色/暗色系统主题下都能看清。
        val controller = WindowInsetsControllerCompat(window, window.decorView)
        controller.isAppearanceLightStatusBars = false
        controller.isAppearanceLightNavigationBars = true
    }
}
