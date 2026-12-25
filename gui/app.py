"""主界面：环境管理、交叉编译、HTTP 共享、日志（PySide6）。"""
from __future__ import annotations

import os
import threading
import webbrowser
from pathlib import Path

from PySide6.QtCore import (
    Qt,
    QTimer,
    Signal,
    QEvent,
    QObject,
    QRectF,
    QSize,
    QVariantAnimation,
    QPropertyAnimation,
    QSequentialAnimationGroup,
    QEasingCurve,
    QPoint,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
    QTextEdit,
    QButtonGroup,
)

from gui.icons import (
    CheckAwareLabel,
    CircleCheckIcon,
    ChevronArrow,
    ExternalLinkIcon,
    FileCodeIcon,
    SparklesIcon,
    make_svg_icon,
)


class RecentCombo(QComboBox):
    """关闭时保持矮；弹出列表按条数加高加宽，避免只露出一行还带滚动箭头。"""

    _ROW_H = 30
    _MAX_ROWS = 10

    def showPopup(self) -> None:
        n = max(1, min(self.count(), self._MAX_ROWS))
        self.setMaxVisibleItems(n)
        view = self.view()
        view.setMinimumHeight(n * self._ROW_H)
        w = max(340, self.width() + 100)
        view.setMinimumWidth(w)
        super().showPopup()

        def _fit() -> None:
            popup = view.window()
            if popup is None or popup is self.window():
                return
            popup.setMinimumWidth(w)
            popup.resize(max(popup.width(), w), max(popup.height(), n * self._ROW_H + 10))

        QTimer.singleShot(0, _fit)


class HeroPillBtn(QFrame):
    """圆角矩形操作钮：手绘圆角底，避免 QFrame QSS radius 在 Windows 不生效。"""

    clicked = Signal()

    def __init__(self, object_name: str = "HeroGhost", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName(object_name)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(32)
        self.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        self._hover = False
        self._primary = object_name == "HeroPrimary"
        self._radius = 8  # 圆角矩形（非胶囊）
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(14, 0, 16, 0)
        self._lay.setSpacing(6)

    def add_content(self, *widgets: QWidget) -> None:
        for w in widgets:
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            self._lay.addWidget(w)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def changeEvent(self, event) -> None:  # noqa: N802
        if event.type() == QEvent.Type.EnabledChange:
            self.update()
        super().changeEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self.isEnabled() and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if not self.isEnabled():
            bg, bd = QColor("#111827"), QColor(C["border"])
        elif self._primary:
            bg = QColor(C["primary_hover"] if self._hover else C["primary"])
            bd = QColor("#2DD4BF" if self._hover else C["accent"])
        else:
            bg = QColor(C["border_input"] if self._hover else C["surface2"])
            bd = QColor("#4B5563" if self._hover else C["border_input"])
        p.setPen(QPen(bd, 1.0))
        p.setBrush(bg)
        p.drawRoundedRect(r, self._radius, self._radius)
        p.end()


class _RotatingArrowIcon(QWidget):
    """双向环形箭头旋转图标（QPainter 绘制）。"""

    def __init__(self, size: int = 20, color: str = "#14b8a6", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._color = QColor(color)
        self._angle = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(360.0)
        self._anim.setDuration(1000)
        self._anim.setLoopCount(-1)
        self._anim.valueChanged.connect(self._on_angle)

    def _on_angle(self, v: float) -> None:
        self._angle = v
        self.update()

    def start(self) -> None:
        if self._anim.state() != QVariantAnimation.State.Running:
            self._anim.start()

    def stop(self) -> None:
        self._anim.stop()
        self._angle = 0.0
        self.update()

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        p.translate(w / 2, w / 2)
        p.rotate(self._angle)
        pw = max(2, int(w / 10))
        pen = QPen(self._color, pw, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        r = (w - pw * 2) / 2
        rect = QRectF(-r, -r, r * 2, r * 2)
        p.drawArc(rect, int(30 * 16), int(120 * 16))
        p.drawArc(rect, int(210 * 16), int(120 * 16))
        p.setBrush(self._color)
        a1 = QPainterPath()
        a1.moveTo(r * 0.7, -r * 0.6)
        a1.lineTo(r * 1.1, -r * 0.1)
        a1.lineTo(r * 0.4, -r * 0.1)
        a1.closeSubpath()
        p.drawPath(a1)
        a2 = QPainterPath()
        a2.moveTo(-r * 0.7, r * 0.6)
        a2.lineTo(-r * 1.1, r * 0.1)
        a2.lineTo(-r * 0.4, r * 0.1)
        a2.closeSubpath()
        p.drawPath(a2)
        p.end()


class ToastNotification(QWidget):
    """实心绿色 toast：持续上下弹跳，到时后淡出关闭。"""

    def __init__(
        self,
        parent: QWidget | None = None,
        text: str = "环境全面检测完成：aarch64 交叉编译器与 Qt 库正常！",
        duration: int = 3000,
    ) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.duration = duration
        self._base_y = 0
        self._init_ui(text)
        self._init_animations()

    def _init_ui(self, text: str) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 10, 20, 10)
        layout.setSpacing(10)
        layout.addWidget(CircleCheckIcon(20, "#FFFFFF", circle=True, parent=self))
        text_label = QLabel(text)
        font = QFont("Microsoft YaHei", 9)
        font.setBold(True)
        text_label.setFont(font)
        text_label.setStyleSheet("color: #FFFFFF; background: transparent; border: none;")
        layout.addWidget(text_label)
        self.adjustSize()

    def paintEvent(self, _e) -> None:  # noqa: N802
        # WA_TranslucentBackground 下样式表背景常不生效，手动画圆角绿底
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#059669"))
        p.drawRoundedRect(self.rect(), 12, 12)
        p.end()

    def _init_animations(self) -> None:
        self._anim_up = QPropertyAnimation(self, b"pos", self)
        self._anim_up.setDuration(350)
        self._anim_up.setEasingCurve(QEasingCurve.Type.OutQuad)
        self._anim_down = QPropertyAnimation(self, b"pos", self)
        self._anim_down.setDuration(350)
        self._anim_down.setEasingCurve(QEasingCurve.Type.InQuad)
        self._bounce_group = QSequentialAnimationGroup(self)
        self._bounce_group.addAnimation(self._anim_up)
        self._bounce_group.addAnimation(self._anim_down)
        self._bounce_group.setLoopCount(-1)

        self._opacity = QGraphicsOpacityEffect(self)
        self._opacity.setOpacity(1.0)
        self.setGraphicsEffect(self._opacity)
        self._fade_out = QPropertyAnimation(self._opacity, b"opacity", self)
        self._fade_out.setDuration(400)
        self._fade_out.setStartValue(1.0)
        self._fade_out.setEndValue(0.0)
        self._fade_out.finished.connect(self.close)

    def show_toast(self, parent_widget: QWidget) -> None:
        # Tool 窗口用全局坐标，贴主窗口右下角
        br = parent_widget.mapToGlobal(parent_widget.rect().bottomRight())
        x = br.x() - self.width() - 24
        y = br.y() - self.height() - 24
        self._base_y = y
        self.move(x, y)
        self._anim_up.setStartValue(QPoint(x, self._base_y))
        self._anim_up.setEndValue(QPoint(x, self._base_y - 12))
        self._anim_down.setStartValue(QPoint(x, self._base_y - 12))
        self._anim_down.setEndValue(QPoint(x, self._base_y))
        self.show()
        self.raise_()
        self._bounce_group.start()
        QTimer.singleShot(self.duration, self.dismiss)

    def dismiss(self) -> None:
        self._bounce_group.stop()
        self._fade_out.start()


from crosskit import build as buildmod
from crosskit import detect, envpack, jobs, netip, settings, wsl, wsl_setup
from crosskit.httpshare import (
    DirectoryShare,
    default_route_ipv4,
    ensure_firewall_allow,
    ethernet_ipv4,
    guess_share_dir,
)
from gui.adv_panel import AdvancedOptionsPanel
from gui.chrome import EdgeResizer, TitleChrome, make_ready_pill, set_ready_pill
from gui.console_card import BuildLogConsoleCard
from gui.share_btn import GoShareButton
from gui.share_page import SharePage
from gui.env_panel import (
    DISTRO_PRESETS,
    build_preset_row,
    build_toolchain_specs,
    card_header,
    form_label,
    hline,
    PathInputField,
)
from gui.theme import C, apply_theme

ENV_RELEASE_URL = "https://github.com/miaotaogou-create/qt-arm64-cross/releases/tag/env-ubuntu-20.04"


def _field_label(text: str, width: int = 76) -> QLabel:
    lb = QLabel(text)
    lb.setObjectName("FieldLabel")
    lb.setFixedWidth(width)
    lb.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    return lb


def _card(title: str = "") -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("Card")
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(14, 12, 14, 12)
    lay.setSpacing(8)
    if title:
        t = QLabel(title)
        t.setObjectName("CardTitle")
        lay.addWidget(t)
    return frame, lay


def _btn(text: str, kind: str = "Ghost") -> QPushButton:
    b = QPushButton(text)
    b.setObjectName(kind)  # Primary / Accent / Ghost
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def _scroll_page() -> tuple[QWidget, QVBoxLayout]:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    inner = QWidget()
    lay = QVBoxLayout(inner)
    lay.setContentsMargins(12, 8, 12, 8)
    lay.setSpacing(10)
    area.setWidget(inner)
    wrap = QWidget()
    wl = QVBoxLayout(wrap)
    wl.setContentsMargins(0, 0, 0, 0)
    wl.addWidget(area)
    return wrap, lay


class MainWindow(QMainWindow):
    sig_log = Signal(str)
    sig_busy_done = Signal(object)  # callable，在 UI 线程执行

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Qt ARM64 交叉编译工具")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Window
            | Qt.WindowType.WindowSystemMenuHint
            | Qt.WindowType.WindowMinimizeButtonHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.resize(1080, 760)
        self.setMinimumSize(900, 600)
        self._chrome: TitleChrome | None = None
        self._resizer = EdgeResizer(self)

        self._busy = False
        self._env_ready = False
        self._action_btns: list[QWidget] = []
        self._busy_keep: set[int] = set()
        self._form_widgets: list[QWidget] = []
        self._share = DirectoryShare()
        self._advanced_open = False
        self._scratch_open = False
        self._cfg = settings.load()
        self._env_banner_labels: list[QLabel] = []
        self._env_hint_lbl: QLabel | None = None
        self._btn_cancel: QPushButton | None = None
        self._recent_log_lines: list[str] = []
        self._btn_download: QPushButton | None = None
        self._pulse_timer: QTimer | None = None
        self._pulse_base = ""
        self._pulse_n = 0
        self._persist_timer = QTimer(self)
        self._persist_timer.setSingleShot(True)
        self._persist_timer.timeout.connect(self._persist)
        self._current_step = 0

        # —— 配置字段 ——
        default_env = self._cfg.get("env_install_dir") or str(
            Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "WSL" / "Ubuntu-20.04"
        )
        self._project = self._cfg.get("project", "") or ""
        self._build_file = self._cfg.get("build_file", "") or ""
        self._build_system = self._cfg.get("build_system", "auto") or "auto"
        self._app_name = self._cfg.get("app_name", "") or ""
        self._out_dir = self._cfg.get("out_dir", "") or ""
        self._out_bin = self._cfg.get("out_bin", "") or ""
        self._jobs_n = int(self._cfg.get("jobs") or 0)
        self._do_bundle = bool(self._cfg.get("do_bundle", True))
        self._do_clean = bool(self._cfg.get("do_clean", False))
        self._use_ffmpeg = bool(self._cfg.get("use_ffmpeg", False))
        self._build_mode = (self._cfg.get("build_mode") or "release").lower()
        if self._build_mode not in ("release", "debug"):
            self._build_mode = "release"
        self._use_ccache = bool(self._cfg.get("use_ccache", True))
        self._plugins = self._cfg.get("plugins", "") or ""
        self._extra_pkg = self._cfg.get("extra_pkgconfig", "") or ""
        self._extra_copy = self._cfg.get("extra_copy", "") or ""
        self._distro = self._cfg.get("distro", wsl.DEFAULT_DISTRO) or wsl.DEFAULT_DISTRO
        if self._distro == "Kirin-ARM64-SDK":
            self._distro = "Kylin-ARM64-SDK"
        self._share_dir = self._cfg.get("share_dir", "") or ""
        self._share_port = int(self._cfg.get("share_port") or 18080)
        self._eth_add_ip = self._cfg.get("eth_add_ip", "") or ""
        self._eth_add_mask = self._cfg.get("eth_add_mask") or "255.255.255.0"
        self._env_install_dir = default_env
        self._env_slim = bool(self._cfg.get("env_slim_export", False))
        self._env_replace = bool(self._cfg.get("env_replace_on_import", False))
        self._last_detect_facts = dict(self._cfg.get("last_detect_facts") or {})
        self._last_detect_ok = dict(self._cfg.get("last_detect_ok") or {})
        self._last_detect_distro_ok = bool(self._cfg.get("last_detect_distro_ok", False))

        self.sig_log.connect(self._append_log)
        self.sig_busy_done.connect(self._run_on_ui)

        self._build_ui()
        if self._project:
            self._refresh_build_files()
        if not self._share_dir:
            self._fill_share_from_project()
        self._set_http_dot(False)

        # 日常主页就是交叉编译；环境未就绪时点按钮会引导去准备
        remembered = bool(self._cfg.get("env_ready", False))
        self._apply_env_ready(remembered)
        self._select_step(1)

        QTimer.singleShot(600, self._maybe_resume_pending_import)
        QTimer.singleShot(200, self._refresh_eth_list)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        root_lay = QVBoxLayout(root)
        root_lay.setContentsMargins(0, 0, 0, 0)
        root_lay.setSpacing(0)

        self._chrome = TitleChrome(self)
        self._chrome.quick_compile.connect(self._on_quick_compile)
        root_lay.addWidget(self._chrome)
        root_lay.addWidget(self._build_step_nav())
        self._stack = QStackedWidget()
        root_lay.addWidget(self._stack, 1)

        page_env, env_lay = _scroll_page()
        self._build_tab_env(env_lay)
        env_lay.addStretch(1)
        self._stack.addWidget(page_env)

        page_compile, compile_lay = _scroll_page()
        compile_lay.setContentsMargins(16, 12, 16, 8)
        compile_lay.setSpacing(16)
        self._build_tab_compile(compile_lay)
        self._stack.addWidget(page_compile)

        page_share, share_lay = _scroll_page()
        self._build_tab_share(share_lay)
        share_lay.addStretch(1)
        self._stack.addWidget(page_share)

        self._build_footer(root_lay)
        self._select_step(0)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._resizer.press(event):
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._resizer.move(event):
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._resizer.release()
        super().mouseReleaseEvent(event)

    def _on_quick_compile(self) -> None:
        self._select_step(1)
        if self._busy:
            return
        self._on_build()

    def _build_step_nav(self) -> QWidget:
        wrap = QFrame()
        wrap.setObjectName("StepNavBar")
        lay = QHBoxLayout(wrap)
        lay.setContentsMargins(16, 8, 16, 8)
        lay.setSpacing(6)
        self._step_cards: list[QFrame] = []
        self._step_num_lbls: list[CheckAwareLabel] = []
        # 日常主线是「交叉编译」；环境/共享是首次与交付辅助
        specs = [
            ("1", "准备环境", "首次导入 WSL 交叉环境包"),
            ("2", "交叉编译", "选工程目录，一键出 ARM64 包"),
            ("3", "共享产物", "可选：HTTP 发给客户机"),
        ]
        for i, (num, name, desc) in enumerate(specs):
            card = QFrame()
            card.setObjectName("StepIdle")
            card.setFrameShape(QFrame.Shape.NoFrame)
            card.setCursor(Qt.CursorShape.PointingHandCursor)
            card.setMinimumHeight(56)
            cl = QHBoxLayout(card)
            cl.setContentsMargins(12, 8, 10, 8)
            cl.setSpacing(10)
            badge = CheckAwareLabel(num)
            badge.setFixedSize(28, 28)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            badge.setStyleSheet(
                f"background:#1e293b; color:#64748b; border:none; border-radius:8px; font-weight:700; font-size:11px;"
            )
            self._step_num_lbls.append(badge)
            texts = QVBoxLayout()
            texts.setSpacing(1)
            texts.setContentsMargins(0, 0, 0, 0)
            n = QLabel(name)
            n.setObjectName("StepTitle")
            d = QLabel(desc)
            d.setObjectName("StepDesc")
            texts.addWidget(n)
            texts.addWidget(d)
            cl.addWidget(badge)
            cl.addLayout(texts, 1)
            if i < len(specs) - 1:
                chev = QLabel("›")
                chev.setObjectName("StepChevron")
                chev.setAlignment(Qt.AlignmentFlag.AlignVCenter)
                cl.addWidget(chev)
            card.mousePressEvent = lambda _e, idx=i: self._select_step(idx)  # type: ignore[method-assign]
            lay.addWidget(card, 1)
            self._step_cards.append(card)

        lay.addStretch(1)

        flow = QFrame()
        flow.setObjectName("FlowHintBox")
        flow.setFrameShape(QFrame.Shape.NoFrame)
        flow.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        fl = QHBoxLayout(flow)
        fl.setContentsMargins(20, 12, 20, 12)
        fl.setSpacing(10)
        self._flow_hint_key = QLabel("当前流程状态：")
        self._flow_hint_key.setObjectName("FlowHintKey")
        self._flow_hint_val = QLabel("检测环境…")
        self._flow_hint_val.setObjectName("FlowHintVal")
        self._flow_hint_val.setWordWrap(False)
        fl.addWidget(self._flow_hint_key)
        fl.addWidget(self._flow_hint_val)
        self._flow_hint = flow  # 兼容 hasattr 检查
        lay.addWidget(flow, 0, Qt.AlignmentFlag.AlignVCenter)
        return wrap

    def _refresh_flow_hint(self) -> None:
        if not hasattr(self, "_flow_hint_val"):
            return
        if self._current_step == 0:
            tip = "环境就绪 → 去交叉编译" if self._env_ready else "点「一键导入环境包」完成首次准备"
        elif self._current_step == 1:
            tip = "选源码目录 → 交叉编译并打包" if self._env_ready else "环境未就绪时请先去「准备环境」"
        else:
            tip = "共享运行中" if self._share.running else "编完后可在此把产物目录共享给客户机"
        self._flow_hint_val.setText(tip)

    def _select_step(self, idx: int) -> None:
        self._current_step = idx
        self._stack.setCurrentIndex(idx)
        for i, card in enumerate(self._step_cards):
            active = i == idx
            card.setObjectName("StepActive" if active else "StepIdle")
            card.style().unpolish(card)
            card.style().polish(card)
            badge = self._step_num_lbls[i]
            if active:
                badge.setText(str(i + 1))
                badge.setStyleSheet(
                    "background:#14b8a6; color:white; border:none; border-radius:8px; font-weight:700; font-size:11px;"
                )
            elif self._env_ready and i == 0:
                badge.setText("✓")
                badge.setStyleSheet(
                    "background:rgba(16,185,129,0.2); color:#34d399; border:none; border-radius:8px; font-weight:700; font-size:12px;"
                )
            else:
                badge.setText(str(i + 1))
                badge.setStyleSheet(
                    "background:#1e293b; color:#64748b; border:none; border-radius:8px; font-weight:700; font-size:11px;"
                )
        self._refresh_flow_hint()

    def _build_footer(self, parent_lay: QVBoxLayout) -> None:
        foot = QFrame()
        foot.setObjectName("AppFooter")
        foot.setFixedHeight(38)
        lay = QHBoxLayout(foot)
        lay.setContentsMargins(16, 0, 16, 0)
        lay.setSpacing(10)

        brand = QLabel("Qt ARM64 交叉编译 Workstation")
        brand.setObjectName("FooterBrand")
        lay.addWidget(brand)

        lay.addStretch(1)

        self._activity_lbl = QLabel("")
        self._activity_lbl.setObjectName("FooterMuted")
        self._activity_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._activity_lbl.setMaximumWidth(360)
        self._activity_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        lay.addWidget(self._activity_lbl, 1)

        self._btn_cancel = QPushButton("取消任务")
        self._btn_cancel.setObjectName("FooterCancel")
        self._btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_cancel.clicked.connect(self._on_cancel)
        self._btn_cancel.setEnabled(False)
        self._btn_cancel.setVisible(False)
        lay.addWidget(self._btn_cancel)

        self._progress = QProgressBar()
        self._progress.setRange(0, 0)
        self._progress.setFixedWidth(96)
        self._progress.setFixedHeight(6)
        self._progress.setTextVisible(False)
        self._progress.setVisible(False)
        lay.addWidget(self._progress, 0, Qt.AlignmentFlag.AlignVCenter)

        sep = QLabel("|")
        sep.setObjectName("FooterSep")
        lay.addWidget(sep)

        self._status_lbl = QLabel("就绪")
        self._status_lbl.setObjectName("FooterMuted")
        lay.addWidget(self._status_lbl)

        sep2 = QLabel("|")
        sep2.setObjectName("FooterSep")
        lay.addWidget(sep2)

        self._footer_wsl = QLabel("WSL2 检测中…")
        self._footer_wsl.setObjectName("FooterWsl")
        lay.addWidget(self._footer_wsl)

        parent_lay.addWidget(foot)

    def _build_tab_env(self, lay: QVBoxLayout) -> None:
        hero = QFrame()
        hero.setObjectName("HeroBannerBad")
        self._env_hero = hero
        hl = QHBoxLayout(hero)
        hl.setContentsMargins(16, 12, 16, 12)
        hl.setSpacing(14)

        icon = QFrame()
        icon.setFixedSize(44, 44)
        icon.setObjectName("HeroIconBad")
        self._env_hero_icon = icon
        il = QHBoxLayout(icon)
        il.setContentsMargins(0, 0, 0, 0)
        mark = CheckAwareLabel("!")
        mark.setObjectName("HeroWarnMark")
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._env_hero_mark = mark
        il.addWidget(mark)
        hl.addWidget(icon)

        mid = QVBoxLayout()
        mid.setSpacing(4)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        title_row.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        title = QLabel("本机 WSL2 交叉编译环境状态")
        title.setObjectName("HeroTitle")
        title_row.addWidget(title, 0, Qt.AlignmentFlag.AlignVCenter)
        self._env_hero_badge = make_ready_pill("检测中…", ok=False, show_check=False)
        title_row.addWidget(self._env_hero_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        title_row.addStretch(1)
        mid.addLayout(title_row)
        ban = QLabel("正在检测交叉环境…")
        ban.setWordWrap(True)
        ban.setObjectName("HeroDesc")
        mid.addWidget(ban)
        self._env_banner_labels.append(ban)
        self._env_hint_lbl = QLabel("")
        self._env_hint_lbl.setObjectName("HeroDesc")
        self._env_hint_lbl.setWordWrap(True)
        mid.addWidget(self._env_hint_lbl)
        hl.addLayout(mid, 1)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        det_wrap = HeroPillBtn("HeroGhost")
        det_wrap.clicked.connect(self._on_detect)
        self._track_action(det_wrap)
        self._detect_icon = _RotatingArrowIcon(14, "#14b8a6")
        self._detect_label = QLabel("重新检测环境")
        self._detect_label.setStyleSheet(
            "background:transparent; border:none; color:#E2E8F0; font-size:12px; font-weight:500;"
        )
        det_wrap.add_content(self._detect_icon, self._detect_label)
        actions.addWidget(det_wrap)
        self._btn_redetect = det_wrap

        self._btn_go_compile = HeroPillBtn("HeroPrimary")
        self._go_text = QLabel("去交叉编译")
        self._go_text.setStyleSheet(
            "background:transparent; border:none; color:#FFFFFF; font-size:12px; font-weight:600;"
        )
        self._go_icon = ExternalLinkIcon(size=12, color="#FFFFFF")
        self._btn_go_compile.add_content(self._go_text, self._go_icon)
        self._btn_go_compile.clicked.connect(lambda: self._select_step(1))
        self._btn_go_compile.setEnabled(False)
        actions.addWidget(self._btn_go_compile)
        self._sync_go_compile_btn_style()
        hl.addLayout(actions)
        self._refresh_env_hint()
        lay.addWidget(hero)

        body_host = QWidget()
        self._env_cols_host = body_host
        self._env_cols_mode: str | None = None
        self._env_left_col = QWidget()
        self._env_right_col = QWidget()
        left = QVBoxLayout(self._env_left_col)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(8)
        right = QVBoxLayout(self._env_right_col)
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(8)

        # —— 左：交叉编译环境包（对齐参考卡片）——
        envp = QFrame()
        envp.setObjectName("Card")
        env_lay = QVBoxLayout(envp)
        env_lay.setContentsMargins(24, 20, 24, 20)
        env_lay.setSpacing(18)
        env_lay.addWidget(card_header("▣", "交叉编译环境包 (WSL Distro)", "Windows Subsystem for Linux"))

        sec1 = QVBoxLayout()
        sec1.setSpacing(10)
        sec1.addWidget(form_label("快捷选择预设发行版 (Distro Presets)"))
        preset_row, self._preset_cards = build_preset_row(self._on_preset_picked)
        self._preset_host = preset_row
        sec1.addWidget(preset_row)
        env_lay.addLayout(sec1)
        self._sync_preset_selection(self._distro_text())

        sec2 = QVBoxLayout()
        sec2.setSpacing(6)
        sec2.addWidget(form_label("WSL 安装目录 (Install Path)"))
        row0 = QHBoxLayout()
        row0.setSpacing(10)
        self._env_path_field = PathInputField(
            self._env_install_dir,
            placeholder=r"C:\Users\...\AppData\Local\WSL\Ubuntu-20.04",
        )
        self.ed_env_install = self._env_path_field.ed
        self._env_path_field.textChanged.connect(lambda t: self._on_field("env_install", t))
        self._track_form(self.ed_env_install)
        row0.addWidget(self._env_path_field, 1)
        b_br = QPushButton("浏览...")
        b_br.setObjectName("EnvGhost")
        b_br.setCursor(Qt.CursorShape.PointingHandCursor)
        b_br.clicked.connect(self._browse_env_install)
        row0.addWidget(b_br)
        sec2.addLayout(row0)
        env_lay.addLayout(sec2)

        sec3 = QVBoxLayout()
        sec3.setSpacing(6)
        sec3.addWidget(form_label("发行版注册标识 (Distro Name)"))
        row1 = QHBoxLayout()
        row1.setSpacing(14)
        self.ed_distro = QLineEdit(self._distro)
        self.ed_distro.setObjectName("PathEdit")
        self.ed_distro.textChanged.connect(self._on_distro_edited)
        self._track_form(self.ed_distro)
        row1.addWidget(self.ed_distro, 1)
        hint = QLabel("提示: 默认保持为 Ubuntu-20.04")
        hint.setObjectName("Muted")
        row1.addWidget(hint)
        sec3.addLayout(row1)
        env_lay.addLayout(sec3)

        div2 = hline()
        env_lay.addWidget(div2)

        opts = QHBoxLayout()
        opts.setSpacing(20)
        self.chk_env_slim = QCheckBox("导出环境包时自动清除 Qt 源码构建缓存")
        self.chk_env_slim.setChecked(self._env_slim)
        self.chk_env_slim.toggled.connect(lambda v: self._on_field("env_slim", v))
        self._track_form(self.chk_env_slim)
        opts.addWidget(self.chk_env_slim)
        self.chk_env_replace = QCheckBox("覆盖已有同名发行版")
        self.chk_env_replace.setChecked(self._env_replace)
        self.chk_env_replace.toggled.connect(lambda v: self._on_field("env_replace", v))
        self._track_form(self.chk_env_replace)
        opts.addWidget(self.chk_env_replace)
        opts.addStretch(1)
        env_lay.addLayout(opts)

        brow = QHBoxLayout()
        brow.setSpacing(12)
        b_imp = QPushButton("一键导入环境包 (.tar.gz)")
        b_imp.setObjectName("EnvPrimary")
        b_imp.setIcon(make_svg_icon("upload", "#FFFFFF", 16))
        b_imp.setIconSize(QSize(16, 16))
        b_imp.setCursor(Qt.CursorShape.PointingHandCursor)
        b_imp.clicked.connect(self._on_import_env)
        self._track_action(b_imp)
        brow.addWidget(b_imp)
        self._btn_download = QPushButton("下载预制环境包")
        self._btn_download.setObjectName("EnvAccent")
        self._btn_download.setIcon(make_svg_icon("download", "#14B8A6", 16))
        self._btn_download.setIconSize(QSize(16, 16))
        self._btn_download.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_download.clicked.connect(self._open_env_release)
        brow.addWidget(self._btn_download)
        b_det = QPushButton("检测环境")
        b_det.setObjectName("EnvGhost")
        b_det.setIcon(make_svg_icon("refresh", "#0D9488", 16))
        b_det.setIconSize(QSize(16, 16))
        b_det.setCursor(Qt.CursorShape.PointingHandCursor)
        b_det.clicked.connect(lambda: self._on_detect())
        self._track_action(b_det)
        brow.addWidget(b_det)
        b_exp = QPushButton("导出环境...")
        b_exp.setObjectName("EnvGhost")
        b_exp.setIcon(make_svg_icon("upload", "#E5E7EB", 16))
        b_exp.setIconSize(QSize(16, 16))
        b_exp.setCursor(Qt.CursorShape.PointingHandCursor)
        b_exp.clicked.connect(self._on_export_env)
        self._track_action(b_exp)
        brow.addWidget(b_exp)
        brow.addStretch(1)
        env_lay.addLayout(brow)
        left.addWidget(envp)

        # —— 右：工具链明细 + 从零搭建 + 检测结果 ——
        self._toolchain_card = build_toolchain_specs()
        right.addWidget(self._toolchain_card)
        self._restore_toolchain_card()

        scratch = QFrame()
        scratch.setObjectName("ScratchCard")
        sc_outer = QVBoxLayout(scratch)
        sc_outer.setContentsMargins(16, 14, 16, 14)
        sc_outer.setSpacing(10)

        # 整行可点：星标 + 标题 + 箭头
        head = QFrame()
        head.setObjectName("ScratchHeader")
        head.setCursor(Qt.CursorShape.PointingHandCursor)
        hl = QHBoxLayout(head)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(8)
        self._scratch_icon = SparklesIcon(16, "#F59E0B")
        self._scratch_icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        hl.addWidget(self._scratch_icon, 0, Qt.AlignmentFlag.AlignVCenter)
        self._scratch_title = QLabel("无现有环境包？从零搭建向导")
        self._scratch_title.setObjectName("ScratchTitle")
        self._scratch_title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        hl.addWidget(self._scratch_title, 1, Qt.AlignmentFlag.AlignVCenter)
        self._scratch_arrow = ChevronArrow(direction="down", color="#94A3B8", size=16)
        self._scratch_arrow.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        hl.addWidget(self._scratch_arrow, 0, Qt.AlignmentFlag.AlignVCenter)
        head.mousePressEvent = self._on_scratch_header_press  # type: ignore[method-assign]
        sc_outer.addWidget(head)

        tip2 = QLabel("无需现成环境包，系统将自动配置全新 WSL Ubuntu 实例并自动编译 Qt 5.14.2 ARM64 工具链。")
        tip2.setObjectName("ScratchDesc")
        tip2.setWordWrap(True)
        sc_outer.addWidget(tip2)

        self._scratch = QWidget()
        self._scratch.setVisible(False)
        sc_lay = QVBoxLayout(self._scratch)
        sc_lay.setContentsMargins(0, 4, 0, 0)
        sc_lay.setSpacing(8)
        scratch_btns: list[QPushButton] = []
        for title, sub, script, btn_text in (
            ("步骤 1: 安装 aarch64 基础工具链", "gcc-aarch64-linux-gnu, g++-aarch64", "setup_cross_focal.sh", "安装工具链"),
            ("步骤 2: 自动编译 Qt 5.14.2 ARM64", "交叉编译 Qt5 源码并配置 mkspecs", "build_qt5142_arm64_cross.sh", "编译 Qt 5.14.2"),
        ):
            step = QFrame()
            step.setObjectName("PresetCard")
            sl = QHBoxLayout(step)
            sl.setContentsMargins(12, 10, 12, 10)
            texts = QVBoxLayout()
            t1 = QLabel(title)
            t1.setObjectName("PresetTitle")
            t2 = QLabel(sub)
            t2.setObjectName("PresetMeta")
            texts.addWidget(t1)
            texts.addWidget(t2)
            sl.addLayout(texts, 1)
            b = QPushButton(btn_text)
            b.setObjectName("EnvGhost")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, s=script: self._on_install(s))
            self._track_action(b)
            scratch_btns.append(b)
            sl.addWidget(b)
            sc_lay.addWidget(step)
        # 两按钮等宽：按较长文案统一最小宽度
        if scratch_btns:
            mw = max(b.sizeHint().width() for b in scratch_btns)
            for b in scratch_btns:
                b.setMinimumWidth(mw)
        sc_outer.addWidget(self._scratch)
        right.addWidget(scratch)

        # ponytail: env_box 保留为隐藏 dummy，避免 _set_env_box 崩溃
        self.env_box = QTextEdit()
        self.env_box.hide()
        right.addStretch(1)

        self._apply_env_cols_layout(max(self.width(), 1000))
        lay.addWidget(self._env_cols_host)

    # ------------------------------------------------------------------ 编译页
    def _build_tab_compile(self, outer: QVBoxLayout) -> None:
        def _c_label(text: str) -> QLabel:
            lb = QLabel(text)
            lb.setObjectName("FieldLabel")
            lb.setFixedWidth(158)
            lb.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            return lb

        # —— 配置卡（对齐参考：标题+最近工程 / 三行路径 / 选项）——
        config = QFrame()
        config.setObjectName("Card")
        # Minimum：矮窗口也不压扁内容，不够高就整页滚动
        config.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        cfg = QVBoxLayout(config)
        cfg.setContentsMargins(20, 16, 20, 16)
        cfg.setSpacing(12)

        # 标题行固定高度，避免「最近工程」外壳比标题高导致视觉偏下/贴底裁切
        head_wrap = QWidget()
        head_wrap.setFixedHeight(28)
        head = QHBoxLayout(head_wrap)
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(8)
        head.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        head.addWidget(FileCodeIcon(20, "#14B8A6"), 0, Qt.AlignmentFlag.AlignVCenter)
        ht = QLabel("选源码目录，一键出包")
        ht.setObjectName("CardHeadTitle")
        head.addWidget(ht, 0, Qt.AlignmentFlag.AlignVCenter)
        head.addStretch(1)

        recent_lbl = QLabel("最近:")
        recent_lbl.setObjectName("RecentLabel")
        head.addWidget(recent_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        shell = QFrame()
        shell.setObjectName("RecentComboShell")
        shell.setFixedHeight(26)
        shell.setMinimumWidth(240)
        shell.setMaximumWidth(360)
        shell.setCursor(Qt.CursorShape.PointingHandCursor)
        shell.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        sl = QHBoxLayout(shell)
        sl.setContentsMargins(10, 0, 6, 0)
        sl.setSpacing(2)

        self.cmb_recent = RecentCombo()
        self.cmb_recent.setObjectName("RecentComboInner")
        self.cmb_recent.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.cmb_recent.setFixedHeight(22)
        self.cmb_recent.setMaxVisibleItems(10)
        self.cmb_recent.addItem("选择最近工程…")
        for p in self._cfg.get("recent_projects") or []:
            self.cmb_recent.addItem(self._recent_display_label(p), p)
        self.cmb_recent.activated.connect(self._on_recent_picked)
        sl.addWidget(self.cmb_recent, 1)

        chev = ChevronArrow("down", "#E5E7EB", 12)
        chev.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        sl.addWidget(chev, 0, Qt.AlignmentFlag.AlignVCenter)

        class _RecentShellFilter(QObject):
            def __init__(self, combo: QComboBox) -> None:
                super().__init__(combo)
                self._combo = combo

            def eventFilter(self, obj, event) -> bool:  # noqa: N802
                if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                    self._combo.showPopup()
                return False

        self._recent_shell_filter = _RecentShellFilter(self.cmb_recent)
        shell.installEventFilter(self._recent_shell_filter)
        head.addWidget(shell, 0, Qt.AlignmentFlag.AlignVCenter)
        cfg.addWidget(head_wrap)
        cfg.addWidget(hline(bright=True))

        # 工程 / 构建 / 产物：左列同宽拉伸，右列按钮统一宽度对齐
        _side_btn_w = 88

        def _side_btn(text: str = "", *, icon: str | None = None, tip: str = "") -> QPushButton:
            b = QPushButton(text)
            b.setObjectName("EnvGhost")
            b.setFixedWidth(_side_btn_w)
            b.setFixedHeight(36)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            if icon:
                b.setIcon(make_svg_icon(icon, "#0D9488", 16))
                b.setIconSize(QSize(16, 16))
            if tip:
                b.setToolTip(tip)
            return b

        # 工程目录（日常唯一必填）
        r0 = QHBoxLayout()
        r0.setSpacing(10)
        r0.addWidget(_c_label("源码目录:"))
        self._proj_path_field = PathInputField(
            self._project,
            placeholder=r"选择含 .pro 或 CMakeLists.txt 的工程目录…",
            folder_color="#F59E0B",
        )
        self.ed_project = self._proj_path_field.ed
        self._proj_path_field.textChanged.connect(lambda t: self._on_field("project", t))
        self._track_form(self.ed_project)
        r0.addWidget(self._proj_path_field, 1)
        b_bp = _side_btn("浏览...")
        b_bp.clicked.connect(self._browse_project)
        r0.addWidget(b_bp)
        cfg.addLayout(r0)

        # 多个构建文件时才显示；单个自动选中并隐藏
        self._build_row = QWidget()
        r1 = QHBoxLayout(self._build_row)
        r1.setContentsMargins(0, 0, 0, 0)
        r1.setSpacing(10)
        r1.addWidget(_c_label("构建文件:"))
        self.build_combo = QComboBox()
        self.build_combo.setObjectName("CompileFieldCombo")
        self.build_combo.setEditable(True)
        self.build_combo.setFixedHeight(36)
        self.build_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        if self._build_file:
            self.build_combo.setEditText(self._build_file)
        self.build_combo.currentTextChanged.connect(lambda t: self._on_field("build_file", t))
        self._track_form(self.build_combo)
        r1.addWidget(self.build_combo, 1)
        b_ref = _side_btn(icon="refresh", tip="刷新构建文件列表")
        b_ref.clicked.connect(self._refresh_build_files)
        r1.addWidget(b_ref)
        self._build_row.setVisible(False)
        cfg.addWidget(self._build_row)

        # 产物目录进高级区外的可选项：默认隐藏，展开高级时一并露出
        self._out_row = QWidget()
        r2 = QHBoxLayout(self._out_row)
        r2.setContentsMargins(0, 0, 0, 0)
        r2.setSpacing(10)
        r2.addWidget(_c_label("产物目录:"))
        self._out_path_field = PathInputField(
            self._out_dir,
            placeholder=r"留空则用工程下 dist/arm64-kylin/…",
            folder_color="#14B8A6",
        )
        self.ed_out_dir = self._out_path_field.ed
        self._out_path_field.textChanged.connect(lambda t: self._on_field("out_dir", t))
        self._track_form(self.ed_out_dir)
        r2.addWidget(self._out_path_field, 1)
        b_bo = _side_btn("浏览...")
        b_bo.clicked.connect(self._browse_out_dir)
        r2.addWidget(b_bo)
        self._out_row.setVisible(False)
        cfg.addWidget(self._out_row)

        cfg.addWidget(hline(bright=True))

        # 高级默认收起：日常不打扰；默认生成运行包
        self._do_bundle = bool(self._cfg.get("do_bundle", True))
        self._adv_panel = AdvancedOptionsPanel(
            do_bundle=self._do_bundle,
            use_ffmpeg=self._use_ffmpeg,
            do_clean=self._do_clean,
            build_mode=self._build_mode,
            use_ccache=self._use_ccache,
            expanded=False,
        )
        self.chk_bundle = self._adv_panel.chk_bundle
        self.chk_ffmpeg = self._adv_panel.chk_ffmpeg
        self.chk_clean = self._adv_panel.chk_clean
        self.chk_ccache = self._adv_panel.chk_ccache
        self._btn_mode_release = self._adv_panel.btn_release
        self._btn_mode_debug = self._adv_panel.btn_debug
        self._track_form(self.chk_bundle)
        self._track_form(self.chk_ffmpeg)
        self._track_form(self.chk_clean)
        self._track_form(self.chk_ccache)
        self._track_form(self._btn_mode_release)
        self._track_form(self._btn_mode_debug)
        self._adv_panel.bundle_changed.connect(lambda v: self._on_field("do_bundle", v))
        self._adv_panel.ffmpeg_changed.connect(lambda v: self._on_field("use_ffmpeg", v))
        self._adv_panel.clean_changed.connect(lambda v: self._on_field("do_clean", v))
        self._adv_panel.ccache_changed.connect(lambda v: self._on_field("use_ccache", v))
        self._adv_panel.build_mode_changed.connect(self._set_build_mode)
        self._adv_panel.expanded_changed.connect(self._on_adv_expanded)
        cfg.addWidget(self._adv_panel)

        self._compile_config = config
        outer.addWidget(config)

        # —— 操作栏：一键出包为主 ——
        action = QFrame()
        action.setObjectName("ActionBar")
        action.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        btn_row = QHBoxLayout(action)
        btn_row.setContentsMargins(14, 10, 14, 10)
        btn_row.setSpacing(10)

        self._btn_build = QPushButton("交叉编译并打包")
        self._btn_build.setObjectName("BtnStartBuild")
        self._btn_build.setIcon(make_svg_icon("play_solid", "#FFFFFF", 16))
        self._btn_build.setIconSize(QSize(16, 16))
        self._btn_build.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_build.setToolTip("交叉编译 aarch64，并生成可拷贝的运行包")
        self._btn_build.clicked.connect(self._on_build)
        self._track_action(self._btn_build)
        btn_row.addWidget(self._btn_build)

        b_out = QPushButton("打开产物文件夹")
        b_out.setObjectName("BtnOpenOutFolder")
        b_out.setIcon(make_svg_icon("folder_open", "#F59E0B", 18, pad_right=6))
        b_out.setIconSize(QSize(24, 18))
        b_out.setCursor(Qt.CursorShape.PointingHandCursor)
        b_out.clicked.connect(self._open_out)
        self._track_action(b_out)
        btn_row.addWidget(b_out)

        btn_row.addStretch(1)

        b_share = GoShareButton()
        b_share.clicked.connect(lambda: self._select_step(2))
        self._track_action(b_share)
        btn_row.addWidget(b_share)

        b_copy = QPushButton()
        b_copy.setObjectName("IconGhost")
        b_copy.setToolTip("复制日志")
        b_copy.setIcon(make_svg_icon("copy", "#E5E7EB", 15))
        b_copy.setIconSize(QSize(15, 15))
        b_copy.setCursor(Qt.CursorShape.PointingHandCursor)
        b_copy.clicked.connect(self._copy_log)
        self._track_action(b_copy, keep_when_busy=True)
        btn_row.addWidget(b_copy)

        b_clear = QPushButton()
        b_clear.setObjectName("IconGhost")
        b_clear.setToolTip("清空日志")
        b_clear.setIcon(make_svg_icon("trash", "#E5E7EB", 15))
        b_clear.setIconSize(QSize(15, 15))
        b_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        b_clear.clicked.connect(self._clear_log)
        btn_row.addWidget(b_clear)
        outer.addWidget(action)

        # —— 日志终端卡 ——
        self._console = BuildLogConsoleCard()
        self._compile_progress = self._console.progress_bar
        self.log = self._console.editor
        self._console.append_line("[INFO] 就绪：选择源码目录后点「交叉编译并打包」")
        self._console.append_line("[INFO] 目标: aarch64 / glibc≤2.31 / Qt 5.14.2（WSL Ubuntu-20.04）")
        outer.addWidget(self._console)
        outer.addStretch(1)

    # ------------------------------------------------------------------ 共享页
    def _build_tab_share(self, lay: QVBoxLayout) -> None:
        page = SharePage()
        self._share_page = page
        self.ed_share_dir = page.ed_share_dir
        self.ed_share_dir.setText(self._share_dir)
        self.ed_share_dir.textChanged.connect(lambda t: self._on_field("share_dir", t))
        self.ed_share_dir.textChanged.connect(lambda t: page.refresh_manifest(t))
        self._track_form(self.ed_share_dir)

        self.sp_port = page.sp_port
        self.sp_port.setValue(self._share_port)
        self.sp_port.valueChanged.connect(lambda v: self._on_field("share_port", v))
        self._track_form(self.sp_port)

        self.ed_share_local = page.ed_share_local
        self.ed_share_urls = page.ed_share_urls
        self._share_state_lbl = page._status_badge
        self._http_dot = page._status_badge

        page.btn_browse.clicked.connect(self._browse_share)
        page.btn_sync.clicked.connect(self._fill_share_from_project)
        page.btn_toggle.clicked.connect(self._on_share_toggle)
        self._track_action(page.btn_toggle, keep_when_busy=True)
        page.btn_copy.clicked.connect(self._share_copy_url)
        page.btn_open.clicked.connect(self._share_open_local)
        page.btn_probe.clicked.connect(self._share_probe_local)

        self.ed_eth_ip = page.ed_eth_ip
        self.ed_eth_ip.setText(self._eth_add_ip)
        self.ed_eth_ip.textChanged.connect(lambda t: self._on_field("eth_add_ip", t))
        self._track_form(self.ed_eth_ip)
        self.ed_eth_mask = page.ed_eth_mask
        self.ed_eth_mask.setText(self._eth_add_mask or "255.255.255.0")
        self.ed_eth_mask.textChanged.connect(lambda t: self._on_field("eth_add_mask", t))
        self._track_form(self.ed_eth_mask)
        page.btn_add_ip.clicked.connect(self._on_add_eth_ip)
        self._track_action(page.btn_add_ip)
        page.btn_uac.clicked.connect(self._on_uac_hint)
        page.remove_ip_requested.connect(self._on_remove_eth_ip_addr)

        page.refresh_manifest(self._share_dir)
        lay.addWidget(page)

    # ------------------------------------------------------------------ 折叠 / 跟踪
    def _set_build_mode(self, mode: str) -> None:
        self._build_mode = "debug" if mode == "debug" else "release"
        self._on_field("build_mode", self._build_mode)

    def _on_adv_expanded(self, expanded: bool) -> None:
        self._advanced_open = bool(expanded)
        # 产物目录只在高级展开时露出，日常默认工程下 dist/
        if hasattr(self, "_out_row"):
            self._out_row.setVisible(bool(expanded))
        cfg = getattr(self, "_compile_config", None)
        if cfg is not None:
            cfg.updateGeometry()
            parent = cfg.parentWidget()
            if parent is not None and parent.layout() is not None:
                parent.layout().activate()

    def _recent_display_label(self, path: str) -> str:
        """最近工程下拉显示：目录名 (xxx.pro)，对齐参考。"""
        p = Path(path)
        name = p.name or path
        if p.is_dir():
            pros = sorted(p.glob("*.pro"))
            if pros:
                return f"{name} ({pros[0].name})"
        return name

    def _on_scratch_header_press(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._toggle_scratch()

    def _toggle_scratch(self) -> None:
        self._scratch_open = not self._scratch_open
        self._scratch.setVisible(self._scratch_open)
        if hasattr(self, "_scratch_arrow"):
            self._scratch_arrow.set_direction("up" if self._scratch_open else "down")

    def _on_preset_picked(self, name: str) -> None:
        """点预设卡：仅支持的发行版写入表单；其余只提示，界面保持不动。"""
        meta = next((p for p in DISTRO_PRESETS if p["name"] == name), None)
        if meta and meta.get("supported") != "1":
            QMessageBox.information(self, "环境包", "暂无环境包，请用 Ubuntu-20.04")
            return
        if hasattr(self, "ed_distro"):
            self.ed_distro.setText(name)
        self._sync_preset_selection(name)
        # 同步建议安装目录末段
        if hasattr(self, "ed_env_install"):
            cur = self.ed_env_install.text().strip()
            base = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "WSL" / name
            preset_tails = ("Ubuntu-20.04", "Ubuntu-22.04", "Kirin-ARM64-SDK", "Kylin-ARM64-SDK")
            if (not cur) or cur.rstrip("\\/").endswith(preset_tails):
                self.ed_env_install.setText(str(base))

    def _on_distro_edited(self, text: str) -> None:
        self._on_field("distro", text)
        self._sync_preset_selection(text.strip())

    def _sync_preset_selection(self, name: str) -> None:
        cards = getattr(self, "_preset_cards", None)
        if not cards:
            return
        for n, card in cards.items():
            card.set_selected(n == name)

    def _on_share_toggle(self) -> None:
        if self._share.running:
            self._share_stop()
        else:
            self._share_start()

    def _restore_toolchain_card(self) -> None:
        if not hasattr(self, "_toolchain_card"):
            return
        facts = getattr(self, "_last_detect_facts", None) or {}
        okmap = getattr(self, "_last_detect_ok", None) or {}
        if not facts and not okmap:
            return
        items = [detect.CheckItem(str(k), str(k), bool(v)) for k, v in okmap.items()]
        self._toolchain_card.apply_report(
            detect.EnvReport(bool(getattr(self, "_last_detect_distro_ok", False)), items, facts=dict(facts))
        )

    def _on_uac_hint(self) -> None:
        QMessageBox.information(
            self,
            "Windows UAC 提权",
            "追加或删除网卡 IP 会弹出系统 UAC 窗口，点「是」后才会写入当前有线网卡。\n"
            "不会改默认网关，只追加辅助地址。",
        )

    def _refresh_env_hint(self) -> None:
        if self._env_hint_lbl is None:
            return
        if self._env_ready:
            self._env_hint_lbl.setText("环境已就绪，可去交叉编译。换机时用「导出…」打环境包给同事。")
        else:
            self._env_hint_lbl.setText("① 下载或自备环境包 → ②「一键导入」→ ③ 就绪后去交叉编译（选目录一键出包）。")

    def _track_action(self, btn: QWidget, *, keep_when_busy: bool = False) -> QWidget:
        self._action_btns.append(btn)
        if keep_when_busy:
            self._busy_keep.add(id(btn))
        return btn

    def _track_form(self, widget: QWidget) -> QWidget:
        self._form_widgets.append(widget)
        return widget

    def _set_form_enabled(self, enabled: bool) -> None:
        for w in self._form_widgets:
            w.setEnabled(enabled)

    def _set_actions_enabled(self, enabled: bool) -> None:
        for b in self._action_btns:
            keep = (not enabled) and id(b) in self._busy_keep
            on = enabled or keep
            b.setEnabled(on)
        if self._btn_cancel is not None:
            self._btn_cancel.setVisible(not enabled)
            self._btn_cancel.setEnabled(not enabled)

    def _run_on_ui(self, fn: object) -> None:
        if callable(fn):
            fn()

    def _ui(self, fn) -> None:
        """工作线程里把回调丢回 UI 线程。"""
        self.sig_busy_done.emit(fn)

    # ------------------------------------------------------------------ 字段 / 持久化
    def _on_field(self, key: str, value) -> None:
        mapping = {
            "project": ("_project",),
            "build_file": ("_build_file",),
            "build_system": ("_build_system",),
            "app_name": ("_app_name",),
            "out_dir": ("_out_dir",),
            "out_bin": ("_out_bin",),
            "jobs": ("_jobs_n",),
            "do_bundle": ("_do_bundle",),
            "do_clean": ("_do_clean",),
            "use_ffmpeg": ("_use_ffmpeg",),
            "build_mode": ("_build_mode",),
            "use_ccache": ("_use_ccache",),
            "plugins": ("_plugins",),
            "extra_pkg": ("_extra_pkg",),
            "extra_copy": ("_extra_copy",),
            "distro": ("_distro",),
            "share_dir": ("_share_dir",),
            "share_port": ("_share_port",),
            "eth_add_ip": ("_eth_add_ip",),
            "eth_add_mask": ("_eth_add_mask",),
            "env_install": ("_env_install_dir",),
            "env_slim": ("_env_slim",),
            "env_replace": ("_env_replace",),
        }
        attrs = mapping.get(key)
        if attrs:
            setattr(self, attrs[0], value)
        self._schedule_persist()

    def _schedule_persist(self) -> None:
        self._persist_timer.start(400)

    def _persist(self) -> None:
        kind, path = self._parse_build_combo()
        settings.save(
            {
                "project": (self.ed_project.text() if hasattr(self, "ed_project") else self._project).strip(),
                "build_file": f"{kind}: {path}" if path else "",
                "build_system": self._build_system,
                "app_name": self._app_name,
                "out_dir": self._out_dir.strip() if isinstance(self._out_dir, str) else str(self._out_dir),
                "out_bin": self._out_bin,
                "jobs": int(self._jobs_n or 0),
                "do_bundle": bool(self._do_bundle),
                "do_clean": bool(self._do_clean),
                "use_ffmpeg": bool(self._use_ffmpeg),
                "build_mode": self._build_mode,
                "use_ccache": bool(self._use_ccache),
                "plugins": self._plugins,
                "extra_pkgconfig": self._extra_pkg,
                "extra_copy": self._extra_copy,
                "distro": (self._distro or "").strip() or wsl.DEFAULT_DISTRO,
                "share_dir": (self._share_dir or "").strip(),
                "share_port": int(self._share_port or 18080),
                "eth_add_ip": (self._eth_add_ip or "").strip(),
                "eth_add_mask": (self._eth_add_mask or "").strip() or "255.255.255.0",
                "env_install_dir": (self._env_install_dir or "").strip(),
                "env_slim_export": bool(self._env_slim),
                "env_replace_on_import": bool(self._env_replace),
                "env_ready": bool(self._env_ready),
                "last_detect_facts": dict(getattr(self, "_last_detect_facts", {}) or {}),
                "last_detect_ok": dict(getattr(self, "_last_detect_ok", {}) or {}),
                "last_detect_distro_ok": bool(getattr(self, "_last_detect_distro_ok", False)),
            }
        )

    def _project_text(self) -> str:
        return self.ed_project.text().strip() if hasattr(self, "ed_project") else self._project.strip()

    def _out_dir_text(self) -> str:
        return self.ed_out_dir.text().strip() if hasattr(self, "ed_out_dir") else self._out_dir.strip()

    def _distro_text(self) -> str:
        if hasattr(self, "ed_distro"):
            return self.ed_distro.text().strip() or wsl.DEFAULT_DISTRO
        return (self._distro or "").strip() or wsl.DEFAULT_DISTRO

    # ------------------------------------------------------------------ 忙碌 / 日志
    def _on_cancel(self) -> None:
        if not self._busy:
            return
        distro = self._distro_text()
        self._append_log("[cancel] 正在取消当前任务…")
        jobs.cancel(distro=distro)

    def _open_env_release(self) -> None:
        webbrowser.open(ENV_RELEASE_URL)

    def _busy_result_msg(self, code: int, ok: str, fail_prefix: str) -> str:
        if code == jobs.CANCELLED:
            return "已取消"
        if code == 0:
            return ok
        return f"{fail_prefix} exit={code}"

    def _fail_summary_from_log(self) -> str:
        blob = "\n".join(self._recent_log_lines[-80:])
        rules = [
            ("磁盘空间可能不足", "磁盘空间不足，请换更大的盘或清理空间后重试。"),
            ("GLIBC_2", "产物需要过高的 glibc，请检查是否链到了过新系统库。"),
            ("libqxcb", "缺少 qxcb 平台插件。请先「检测环境」，必要时重新导入环境包。"),
            ("qxcb", "缺少 qxcb 平台插件。请先「检测环境」，必要时重新导入环境包。"),
            ("pkg-config", "pkg-config 失败。若勾了「附加 FFmpeg」，请确认环境包含 FFmpeg 开发库。"),
            ("找不到产物", "找不到可执行文件。请在高级里填写「可执行文件」路径，或检查工程 TARGET。"),
            ("missing", "交叉环境不完整。请去「1 环境」导入环境包或点「检测环境」。"),
            ("ERROR:", None),
        ]
        for key, tip in rules:
            if key in blob:
                if tip:
                    return tip
                for line in reversed(self._recent_log_lines):
                    if "ERROR:" in line or line.strip().startswith("ERROR"):
                        return line.strip()[:200]
        return "请查看「2 编译」页日志中的 ERROR / 最后几行。"

    def _confirm_distro(self) -> bool:
        d = self._distro_text()
        if hasattr(self, "ed_distro"):
            self.ed_distro.setText(d)
        self._distro = d
        if d == wsl.DEFAULT_DISTRO:
            return True
        r = QMessageBox.question(
            self,
            "发行版名称",
            f"当前发行版为「{d}」（默认是 {wsl.DEFAULT_DISTRO}）。\n"
            "导入 / 导出 / 检测都会用这个名字。确认继续？",
        )
        return r == QMessageBox.StandardButton.Yes

    def _sync_build_enabled(self) -> None:
        # 主按钮始终可点；环境未就绪时点下去再提示，不灰掉
        on = not self._busy
        if hasattr(self, "_btn_build"):
            self._btn_build.setEnabled(on)
        if self._chrome is not None:
            self._chrome.set_quick_enabled(on)

    def _clear_log(self) -> None:
        self._console.clear()
        self._recent_log_lines.clear()

    def _on_clean_cache_hint(self) -> None:
        """勾选全量清理，下次编译会清缓存；仅提示，不立刻删目录。"""
        if hasattr(self, "chk_clean"):
            self.chk_clean.setChecked(True)
        self._append_log("[CLEAN] 已勾选「全量清理」，下次一键编译将清空构建缓存。")
        self._append_log("[SUCCESS] 准备就绪。")

    def _set_env_box(self, text: str) -> None:
        self.env_box.setPlainText(text)

    def _sync_go_compile_btn_style(self) -> None:
        if not hasattr(self, "_go_text"):
            return
        on = self._btn_go_compile.isEnabled()
        fg = "#FFFFFF" if on else C["idle"]
        self._go_text.setStyleSheet(
            f"background:transparent; border:none; color:{fg}; font-size:12px; font-weight:600;"
        )
        self._go_icon.set_color(fg)

    def _start_detect_spin(self) -> None:
        self._detect_icon.start()
        self._detect_label.setText("检测中...")
        self._btn_redetect.setEnabled(False)

    def _stop_detect_spin(self) -> None:
        self._detect_icon.stop()
        self._detect_label.setText("重新检测环境")
        if not self._busy:
            self._btn_redetect.setEnabled(True)

    def _show_toast(self, msg: str, duration: int = 3500) -> None:
        """右下角绿色 toast：持续上下弹跳，到时淡出关闭。"""
        toast = ToastNotification(parent=self, text=msg, duration=duration)
        # 保留引用，避免被 GC 提前销毁
        if not hasattr(self, "_active_toasts"):
            self._active_toasts: list[ToastNotification] = []
        self._active_toasts = [t for t in self._active_toasts if t.isVisible()]
        self._active_toasts.append(toast)
        toast.destroyed.connect(lambda *_: self._active_toasts.remove(toast) if toast in self._active_toasts else None)
        toast.show_toast(self)

    def _apply_env_ready(self, ready: bool) -> None:
        self._env_ready = ready
        self._schedule_persist()
        if ready:
            text = (
                "检测到完整的 WSL2 Linux 交叉编译镜像。已预装 ARM64 交叉编译器 "
                "(aarch64-linux-gnu-g++) 和 Qt 5.14.2 独立依赖，无需重复初始化。"
            )
            fg = "#94a3b8"
            badge = "环境就绪 — 可直接编译"
            hero_obj = "HeroBanner"
            if hasattr(self, "_footer_wsl"):
                self._footer_wsl.setText(f"WSL2 {self._distro_text()} (aarch64)")
        else:
            text = "环境未就绪 — 请先下载并导入环境包"
            fg = C["err"]
            badge = "环境未就绪"
            hero_obj = "HeroBannerBad"
            if hasattr(self, "_footer_wsl"):
                self._footer_wsl.setText("WSL2 环境未就绪")
        if self._chrome is not None:
            self._chrome.set_env_ready(ready, self._distro_text())
        if hasattr(self, "_env_hero"):
            self._env_hero.setObjectName(hero_obj)
            self._env_hero.style().unpolish(self._env_hero)
            self._env_hero.style().polish(self._env_hero)
        if hasattr(self, "_env_hero_icon") and hasattr(self, "_env_hero_mark"):
            self._env_hero_icon.setObjectName("HeroIconOk" if ready else "HeroIconBad")
            self._env_hero_icon.style().unpolish(self._env_hero_icon)
            self._env_hero_icon.style().polish(self._env_hero_icon)
            if ready:
                self._env_hero_mark.setText("✓")
                self._env_hero_mark.setObjectName("HeroCheckCircle")
                self._env_hero_mark.setFixedSize(22, 22)
            else:
                self._env_hero_mark.setText("!")
                self._env_hero_mark.setObjectName("HeroWarnMark")
                self._env_hero_mark.setFixedSize(44, 44)
            self._env_hero_mark.style().unpolish(self._env_hero_mark)
            self._env_hero_mark.style().polish(self._env_hero_mark)
        if hasattr(self, "_env_hero_badge"):
            set_ready_pill(self._env_hero_badge, badge, ok=ready)
        if hasattr(self, "_btn_go_compile"):
            self._btn_go_compile.setEnabled(ready and not self._busy)
            self._sync_go_compile_btn_style()
        for lbl in self._env_banner_labels:
            lbl.setText(text)
            lbl.setStyleSheet(f"color:{fg};")
        self._refresh_env_hint()
        self._refresh_flow_hint()
        # 只刷新步骤角标，避免重复切页
        if hasattr(self, "_step_cards") and hasattr(self, "_step_num_lbls"):
            for i, badge_lbl in enumerate(self._step_num_lbls):
                active = i == self._current_step
                if active:
                    badge_lbl.setText(str(i + 1))
                    badge_lbl.setStyleSheet(
                        f"background:{C['accent']}; color:white; border-radius:8px; font-weight:700; font-size:11px;"
                    )
                elif ready and i == 0:
                    badge_lbl.setText("✓")
                    badge_lbl.setStyleSheet(
                        f"background:rgba(16,185,129,0.2); color:{C['ok']}; border-radius:8px; font-weight:700;"
                    )
                else:
                    badge_lbl.setText(str(i + 1))
                    badge_lbl.setStyleSheet(
                        f"background:{C['surface2']}; color:{C['muted']}; border-radius:8px; font-weight:700; font-size:11px;"
                    )
        if not self._busy:
            self._sync_build_enabled()

    def _show_log_tab(self) -> None:
        self._select_step(1)

    def _pill(self, text: str, fg: str | None = None) -> None:
        if self._chrome is not None:
            self._chrome.set_busy_text(text, fg)

    def _set_http_dot(self, on: bool) -> None:
        if hasattr(self, "_share_page"):
            self._share_page.set_running(on)

    def _log_color_for(self, line: str) -> str:
        low = line.lower()
        if "error" in low or "fail" in low or "失败" in line or line.strip().startswith("ERROR"):
            return C["err"]
        if " ok" in low or low.startswith("[ok]") or "成功" in line or "就绪" in line:
            return C["ok"]
        if line.startswith("[http]") or line.startswith("[env]") or line.startswith("[net]") or line.startswith("[detect]"):
            return C["accent"]
        return C["log_fg"]

    def _set_activity_line(self, line: str) -> None:
        raw = (line or "").strip()
        if not raw:
            self._activity_lbl.setText("")
            self._activity_lbl.setToolTip("")
            return
        w = max(self._activity_lbl.maximumWidth(), 120)
        elided = self._activity_lbl.fontMetrics().elidedText(raw, Qt.TextElideMode.ElideLeft, w)
        self._activity_lbl.setText(elided)
        self._activity_lbl.setToolTip(raw if elided != raw else "")

    def _append_log(self, line: str) -> None:
        self._recent_log_lines.append(line)
        if len(self._recent_log_lines) > 400:
            self._recent_log_lines = self._recent_log_lines[-300:]

        self._console.append_line(line)

        # 共享已就绪后，[http] 诊断日志只进控制台，避免底栏活动区被长句截断
        if self._busy or not (line.startswith("[http]") and self._share.running):
            self._set_activity_line(line)

    def _start_pulse(self, base: str) -> None:
        self._stop_pulse()
        self._pulse_base = base.rstrip(".")
        self._pulse_n = 0
        self._pulse_timer = QTimer(self)
        self._pulse_timer.timeout.connect(self._pulse_tick)
        self._pulse_timer.start(400)
        self._pulse_tick()

    def _pulse_tick(self) -> None:
        self._pulse_n = (self._pulse_n % 3) + 1
        dots = "." * self._pulse_n
        text = f"{self._pulse_base}{dots}"
        self._status_lbl.setText(text)
        self._pill(text, "#FDE68A")

    def _stop_pulse(self) -> None:
        if self._pulse_timer is not None:
            self._pulse_timer.stop()
            self._pulse_timer.deleteLater()
            self._pulse_timer = None

    def _set_busy(self, busy: bool, msg: str = "") -> None:
        self._busy = busy
        self._set_actions_enabled(not busy)
        self._set_form_enabled(not busy)
        self._sync_build_enabled()
        text = msg or ("忙碌…" if busy else "就绪")
        self._status_lbl.setText(text)
        if hasattr(self, "_compile_progress"):
            self._compile_progress.setVisible(busy)
        if busy:
            self._progress.setVisible(True)
            if self._btn_cancel is not None:
                self._btn_cancel.setVisible(True)
                self._btn_cancel.setEnabled(True)
            self._start_pulse(text.rstrip("…").rstrip("."))
            self._pill(text, "#FDE68A")
        else:
            self._progress.setVisible(False)
            if self._btn_cancel is not None:
                self._btn_cancel.setVisible(False)
                self._btn_cancel.setEnabled(False)
            self._stop_pulse()
            self._activity_lbl.setText("")
            self._activity_lbl.setToolTip("")
            if "共享" in text:
                self._pill(text.replace("HTTP ", ""), "#99F6E4")
            elif text.startswith("成功") or text.startswith("环境就绪"):
                self._pill("环境就绪" if "环境就绪" in text else "成功", "#86EFAC")
            elif text.startswith("已取消"):
                self._pill("已取消", "#FDE68A")
            elif text.startswith("失败") or "失败" in text or "不完整" in text:
                self._pill("失败" if "失败" in text else "环境缺项", "#FCA5A5")
            else:
                self._pill("空闲" if text == "就绪" else text, "#99F6E4")
            self._status_lbl.setText(text)
        if hasattr(self, "_btn_go_compile"):
            self._btn_go_compile.setEnabled((not busy) and self._env_ready)
            self._sync_go_compile_btn_style()

    # ------------------------------------------------------------------ 工程 / 浏览
    def _on_recent_picked(self, idx: int) -> None:
        if idx <= 0:
            return
        path = self.cmb_recent.itemData(idx)
        if not path:
            path = self.cmb_recent.itemText(idx)
        if path:
            self._set_project(str(path))

    def _set_project(self, path: str) -> None:
        self.ed_project.setText(path)
        self.build_combo.setEditText("")
        self._refresh_build_files()
        self._reset_out_dir_if_foreign()
        if not self.ed_share_dir.text().strip():
            self._fill_share_from_project()

    def _reset_out_dir_if_foreign(self) -> None:
        proj = self._project_text()
        out = self._out_dir_text()
        if not proj or not out:
            return
        try:
            Path(out).resolve().relative_to(Path(proj).resolve())
        except (ValueError, OSError):
            self.ed_out_dir.setText("")

    def _browse_project(self) -> None:
        d = QFileDialog.getExistingDirectory(
            self, "选择工程目录", self._project_text() or os.path.expanduser("~")
        )
        if d:
            self._set_project(d)

    def _browse_out_dir(self) -> None:
        init = self._out_dir_text() or self._project_text() or os.path.expanduser("~")
        if init and not Path(init).is_dir():
            init = self._project_text() or os.path.expanduser("~")
        d = QFileDialog.getExistingDirectory(self, "选择产物目录（压缩包放置位置）", init)
        if d:
            self.ed_out_dir.setText(d)

    def _browse_share(self) -> None:
        d = QFileDialog.getExistingDirectory(
            self,
            "选择共享目录",
            self.ed_share_dir.text().strip() or self._project_text() or os.path.expanduser("~"),
        )
        if d:
            self.ed_share_dir.setText(d)

    def _browse_env_install(self) -> None:
        d = QFileDialog.getExistingDirectory(
            self, "选择安装目录", self.ed_env_install.text().strip() or os.path.expanduser("~")
        )
        if d:
            self.ed_env_install.setText(d)

    def _fill_share_from_project(self) -> None:
        out = self._out_dir_text()
        if out and Path(out).is_dir():
            self.ed_share_dir.setText(out)
            return
        g = guess_share_dir(self._project_text(), self._app_name)
        if g is not None:
            self.ed_share_dir.setText(str(g))
            if not self._out_dir_text():
                self.ed_out_dir.setText(str(g))

    def _refresh_build_files(self) -> None:
        files = buildmod.discover_build_files(self._project_text())
        values = [f"{k}: {p}" for k, p in files]
        cur = self.build_combo.currentText().strip()
        self.build_combo.blockSignals(True)
        self.build_combo.clear()
        self.build_combo.addItems(values)
        if not values:
            self.build_combo.setEditText("")
            self.build_combo.blockSignals(False)
            if hasattr(self, "_build_row"):
                self._build_row.setVisible(False)
            return
        if cur not in values:
            cur = values[0]
        self.build_combo.setCurrentText(cur)
        self.build_combo.blockSignals(False)
        self._build_file = cur
        self._parse_build_combo()
        self._reset_out_dir_if_foreign()
        # 仅当有多个候选时才让用户选，否则自动用第一个并藏起来
        if hasattr(self, "_build_row"):
            self._build_row.setVisible(len(values) > 1)

    def _parse_build_combo(self) -> tuple[str, str]:
        raw = self.build_combo.currentText().strip() if hasattr(self, "build_combo") else self._build_file
        if ": " in raw and raw.split(": ", 1)[0] in ("qmake", "cmake"):
            kind, path = raw.split(": ", 1)
            self._build_system = kind
            return kind, path
        if raw.endswith(".pro"):
            return "qmake", raw
        if raw.endswith("CMakeLists.txt"):
            return "cmake", raw
        return self._build_system, raw

    # ------------------------------------------------------------------ 共享业务
    def _share_start(self) -> None:
        if self._busy:
            return
        if self._share.running:
            QMessageBox.information(self, "提示", "共享已在运行")
            return
        directory = self.ed_share_dir.text().strip()
        if not directory or not Path(directory).is_dir():
            QMessageBox.critical(self, "错误", "请先选择有效的共享目录（可用「用产物目录」）")
            return
        port = int(self.sp_port.value() or 18080)
        self._set_busy(True, "启动共享…")
        self._append_log(f"[http] 正在启动共享 :{port} …")
        self._share_state_lbl.setText("启动中…")

        def work() -> None:
            err: str | None = None
            try:
                self._share.start(directory, port)
            except OSError as e:
                err = str(e)

            if err:

                def fail() -> None:
                    self._append_log(f"[http] 启动失败: {err}")
                    self._share_page.set_running(False)
                    self._set_busy(False, "共享启动失败")
                    QMessageBox.critical(self, "错误", f"无法监听端口 {port}: {err}")

                self._ui(fail)
                return

            local = self._share.local_url()
            quick_ip = default_route_ipv4() or "127.0.0.1"
            primary = f"http://{quick_ip}:{port}/"

            def live() -> None:
                try:
                    self.ed_share_urls.setText(primary or "—")
                    self._share_page.set_loop_url(local or f"http://127.0.0.1:{port}/")
                    self._share_page.set_running(True, f"运行中 · 端口 {port}")
                    self._share_page.refresh_manifest(directory)
                    self._share_state_lbl.setToolTip(f"运行中 · 端口 {port}")
                    self._set_http_dot(True)
                    self._persist()
                    self._append_log(f"[http] 共享已启动: {directory}")
                    self._append_log(f"[http] 本机: {local}")
                    self._append_log(f"[http] 局域网: {primary}")
                finally:
                    self._set_busy(False, f"HTTP 共享中 :{port}")
                    self._pill(f"共享 :{port}", "#99F6E4")

            self._ui(live)

            def post() -> None:
                ensure_firewall_allow(port, on_line=lambda line: self.sig_log.emit(line))
                ok, detail = self._share.probe_local()
                self._ui(lambda: self._append_log(f"[http] 本机自检: {detail}"))
                eth = ethernet_ipv4()
                if eth and self._share.running:
                    better = self._share.primary_url()

                    def refresh_lan() -> None:
                        if not self._share.running or not better:
                            return
                        self.ed_share_urls.setText(better)
                        self._share_page.refresh_qr()
                        self._append_log(f"[http] 有线网卡: {better}")

                    self._ui(refresh_lan)

            threading.Thread(target=post, daemon=True).start()

        threading.Thread(target=work, daemon=True).start()

    def _share_stop(self) -> None:
        if not self._share.running:
            self.ed_share_urls.setText("—")
            self._share_page.set_loop_url("—")
            self._share_page.set_running(False)
            self._set_http_dot(False)
            return
        self._share.stop()
        self.ed_share_urls.setText("—")
        self._share_page.set_loop_url("—")
        self._share_page.set_running(False)
        self._set_http_dot(False)
        self._append_log("[http] 共享已停止")
        self._set_busy(False, "就绪")

    def _share_copy_url(self) -> None:
        url = self._share.primary_url()
        if not url:
            QMessageBox.information(self, "提示", "请先启动共享")
            return
        QApplication.clipboard().setText(url)
        self._status_lbl.setText("局域网地址已复制")

    def _refresh_eth_list(self) -> None:
        adapters = netip.list_ethernet_adapters()
        self._share_page.refresh_nics(adapters)

    def _on_add_eth_ip(self) -> None:
        if self._busy:
            return
        ip = self.ed_eth_ip.text().strip()
        mask = self.ed_eth_mask.text().strip() or "255.255.255.0"
        if not ip:
            QMessageBox.critical(self, "错误", "请填写要附加的 IP")
            return
        self._persist()

        def work() -> None:
            self._ui(lambda: self._set_busy(True, "添加网卡 IP…"))
            status, msg = netip.add_ethernet_ipv4(ip, mask, on_line=lambda line: self.sig_log.emit(line))

            def done() -> None:
                self._append_log(f"[net] {msg}")
                self._refresh_eth_list()
                self._set_busy(False, "就绪" if status in ("ok", "exists") else f"失败: {msg}")
                if status in ("ok", "exists"):
                    QMessageBox.information(self, "网卡 IP", msg)
                else:
                    QMessageBox.critical(self, "网卡 IP", msg)

            self._ui(done)

        threading.Thread(target=work, daemon=True).start()

    def _on_remove_eth_ip_addr(self, ip: str) -> None:
        if self._busy:
            return
        ip = (ip or "").strip()
        if not ip:
            return
        if (
            QMessageBox.question(self, "确认", f"从有线网卡删除附加地址 {ip}？")
            != QMessageBox.StandardButton.Yes
        ):
            return

        def work() -> None:
            self._ui(lambda: self._set_busy(True, "删除网卡 IP…"))
            status, msg = netip.remove_ethernet_ipv4(ip, on_line=lambda line: self.sig_log.emit(line))

            def done() -> None:
                self._append_log(f"[net] {msg}")
                self._refresh_eth_list()
                self._set_busy(False, "就绪" if status == "ok" else f"失败: {msg}")
                if status == "ok":
                    QMessageBox.information(self, "网卡 IP", msg)
                else:
                    QMessageBox.critical(self, "网卡 IP", msg)

            self._ui(done)

        threading.Thread(target=work, daemon=True).start()

    def _share_open_local(self) -> None:
        url = self._share.local_url()
        if not url:
            QMessageBox.information(self, "提示", "请先启动共享")
            return
        ok, detail = self._share.probe_local()
        self._append_log(f"[http] 打开前自检: {detail}")
        if not ok:
            if (
                QMessageBox.question(
                    self,
                    "本机自检未通过",
                    f"{detail}\n\n服务已在监听，仍用浏览器打开本机地址？\n（与 Clash 无关，板端 wget 不受影响）",
                )
                != QMessageBox.StandardButton.Yes
            ):
                return
        try:
            os.startfile(url)  # noqa: S606
        except OSError as e:
            QMessageBox.critical(self, "错误", f"无法打开浏览器: {e}")

    def _share_probe_local(self) -> None:
        if not self._share.running:
            QMessageBox.information(self, "提示", "请先启动共享")
            return
        ok, detail = self._share.probe_local()
        self._append_log(f"[http] 自检: {detail}")
        if ok:
            QMessageBox.information(self, "自检通过", f"本机服务正常（已绕过系统代理）。\n{detail}")
        else:
            QMessageBox.critical(
                self,
                "自检失败",
                f"{detail}\n\n可换端口（如 18080）后重试；浏览器打不开时请让代理绕过 localhost。",
            )

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._apply_env_responsive(event.size().width())

    def _apply_env_responsive(self, width: int) -> None:
        host = getattr(self, "_preset_host", None)
        if host is not None and hasattr(host, "update_responsive_layout"):
            host.update_responsive_layout(width)
        self._apply_env_cols_layout(width)

    def _apply_env_cols_layout(self, width: int) -> None:
        if not hasattr(self, "_env_cols_host"):
            return
        mode = "desktop" if width >= 900 else "mobile"
        if getattr(self, "_env_cols_mode", None) == mode:
            return
        self._env_cols_mode = mode
        old = self._env_cols_host.layout()
        if old is not None:
            old.removeWidget(self._env_left_col)
            old.removeWidget(self._env_right_col)
            QWidget().setLayout(old)
        if mode == "desktop":
            lay = QHBoxLayout(self._env_cols_host)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(10)
            lay.addWidget(self._env_left_col, 3)
            lay.addWidget(self._env_right_col, 2)
        else:
            lay = QVBoxLayout(self._env_cols_host)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(10)
            lay.addWidget(self._env_left_col)
            lay.addWidget(self._env_right_col)

    def closeEvent(self, event) -> None:  # noqa: N802
        self._persist()
        try:
            self._share.stop()
        except Exception:
            pass
        event.accept()

    # ------------------------------------------------------------------ 环境导入导出
    def _on_export_env(self) -> None:
        if self._busy:
            return
        if not self._confirm_distro():
            return
        distro = self._distro_text()
        path, _ = QFileDialog.getSaveFileName(
            self,
            "导出交叉编译环境包",
            f"{distro}-cross-env.tar.gz",
            "环境包 (*.tar.gz);;未压缩 tar (*.tar);;全部 (*.*)",
        )
        if not path:
            return
        slim = bool(self.chk_env_slim.isChecked())
        tip = (
            "将导出完整 WSL 发行版（含已安装的 Qt、sysroot、FFmpeg、交叉编译器）。\n"
            + ("另：会删除 /opt/qt5142-cross 源码缓存以减小体积，不影响交叉编译。\n" if slim else "")
            + "体积可能数 GB，耗时较长。继续？"
        )
        if QMessageBox.question(self, "导出环境包", tip) != QMessageBox.StandardButton.Yes:
            return
        self._persist()
        self._show_log_tab()
        low = path.lower()
        compress = low.endswith(".tar.gz") or low.endswith(".tgz") or not low.endswith(".tar")
        jobs.begin()
        self._set_busy(True, "导出环境包…")

        def work() -> None:
            code = envpack.export_distro(
                path,
                distro=distro,
                slim=slim,
                compress=compress,
                on_line=lambda line: self.sig_log.emit(line),
            )

            def done() -> None:
                self._append_log(f"[env] 导出结束 exit={code}")
                msg = self._busy_result_msg(code, "导出成功", "导出失败")
                self._set_busy(False, msg)
                if code not in (0, jobs.CANCELLED):
                    QMessageBox.critical(self, "导出失败", self._fail_summary_from_log())

            self._ui(done)

        threading.Thread(target=work, daemon=True).start()

    def _on_import_env(self) -> None:
        if self._busy:
            return
        if not self._confirm_distro():
            return
        distro = self._distro_text()
        archive, _ = QFileDialog.getOpenFileName(
            self,
            "选择环境包",
            "",
            "环境包 (*.tar.gz *.tgz *.tar);;全部 (*.*)",
        )
        if not archive:
            return
        install_dir = self.ed_env_install.text().strip()
        if not install_dir:
            QMessageBox.critical(self, "错误", "请填写导入安装目录")
            return
        replace = bool(self.chk_env_replace.isChecked())
        if wsl_setup.wsl_usable() and wsl.distro_exists(distro) and not replace:
            if (
                QMessageBox.question(
                    self,
                    "已有同名环境",
                    f"本机已有发行版「{distro}」。\n是否覆盖后重新导入？",
                )
                == QMessageBox.StandardButton.Yes
            ):
                replace = True
                self.chk_env_replace.setChecked(True)
            else:
                return
        tip = (
            "将自动：启用 WSL（如需要）→ 导入交叉环境。\n"
            f"发行版：{distro}\n安装到：{install_dir}\n"
            "启用 WSL 时可能弹出 UAC，请点「是」。\n"
        )
        need = envpack.estimate_import_need_bytes(Path(archive))
        free = envpack.free_bytes(install_dir)
        if free is not None:
            tip += f"目标盘剩余约 {free / (1024**3):.1f} GB（建议至少约 {need / (1024**3):.1f} GB）。\n"
            if free < need:
                tip += "空间可能不足，导入可能失败。\n"
        tip += "继续？"
        if QMessageBox.question(self, "一键导入环境包", tip) != QMessageBox.StandardButton.Yes:
            return
        self._persist()
        self._start_import(archive, install_dir, distro, replace)

    def _start_import(self, archive: str, install_dir: str, distro: str, replace: bool) -> None:
        self._select_step(1)
        jobs.begin()
        self._set_busy(True, "准备 WSL / 导入环境…")

        def work() -> None:
            code = envpack.import_distro(
                archive,
                install_dir,
                distro=distro,
                replace=replace,
                set_default=True,
                auto_enable_wsl=True,
                on_line=lambda line: self.sig_log.emit(line),
            )

            def done() -> None:
                self._append_log(f"[env] 导入结束 exit={code}")
                if code == jobs.CANCELLED:
                    self._set_busy(False, "已取消")
                    return
                if code == 2:
                    settings.save(
                        {
                            "pending_import_archive": archive,
                            "pending_import_dir": install_dir,
                            "pending_import_distro": distro,
                            "pending_import_replace": replace,
                        }
                    )
                    self._set_busy(False, "请重启后再打开本工具")
                    QMessageBox.information(
                        self,
                        "需要重启",
                        "已尝试启用 WSL，但需要重启 Windows 一次才能继续。\n\n"
                        "请重启电脑，然后重新打开本工具——会自动接着导入刚才选中的环境包。",
                    )
                elif code == 0:
                    self._clear_pending_import()
                    self._set_busy(False, "导入成功")
                    QMessageBox.information(
                        self, "导入成功", "环境已导入，正在自动检测。通过后即可去「2 编译」。"
                    )
                    self._on_detect()
                else:
                    self._set_busy(False, f"导入失败 exit={code}")
                    QMessageBox.critical(
                        self,
                        "导入失败",
                        self._fail_summary_from_log() + "\n\n若取消了 UAC，请再点一次「一键导入」。",
                    )

            self._ui(done)

        threading.Thread(target=work, daemon=True).start()

    def _clear_pending_import(self) -> None:
        settings.save(
            {
                "pending_import_archive": "",
                "pending_import_dir": "",
                "pending_import_distro": "",
                "pending_import_replace": False,
            }
        )

    def _maybe_resume_pending_import(self) -> None:
        cfg = settings.load()
        archive = (cfg.get("pending_import_archive") or "").strip()
        if not archive:
            return
        install_dir = (cfg.get("pending_import_dir") or "").strip() or self.ed_env_install.text().strip()
        distro = (cfg.get("pending_import_distro") or "").strip() or self._distro_text()
        replace = bool(cfg.get("pending_import_replace", False))
        if not Path(archive).is_file():
            self._append_log(f"[env] 待续导入的环境包已不存在: {archive}")
            self._clear_pending_import()
            return
        if (
            QMessageBox.question(
                self,
                "继续导入",
                "检测到上次因启用 WSL 需要重启，导入尚未完成。\n\n"
                f"环境包：{archive}\n是否现在继续导入？",
            )
            != QMessageBox.StandardButton.Yes
        ):
            if (
                QMessageBox.question(
                    self, "放弃", "是否清除「待续导入」记录？（以后需手动再选文件）"
                )
                == QMessageBox.StandardButton.Yes
            ):
                self._clear_pending_import()
            return
        self.ed_env_install.setText(install_dir)
        self.ed_distro.setText(distro)
        self.chk_env_replace.setChecked(replace)
        self._start_import(archive, install_dir, distro, replace)

    def _on_detect(self) -> None:
        if self._busy:
            return
        if not self._confirm_distro():
            return
        jobs.begin()
        self._set_busy(True, "检测环境")
        self._append_log("==== 开始检测环境 ====")
        self._append_log("[detect] 准备调用 WSL（可能稍慢，请看底栏进度）…")
        self._set_env_box("检测中…")
        self._start_detect_spin()

        def work() -> None:
            report = detect.detect(
                self._distro_text(),
                on_line=lambda line: self.sig_log.emit(line),
            )

            def ui() -> None:
                self._stop_detect_spin()
                if jobs.is_cancelled():
                    self._set_env_box("已取消")
                    self._set_busy(False, "已取消")
                    return
                lines = []
                for it in report.items:
                    mark = "OK" if it.ok else "缺"
                    lines.append(f"[{mark}] {it.label}")
                    if not it.ok and it.fix:
                        lines.append(f"      → {it.fix}")
                self._set_env_box("\n".join(lines) or "(无结果)")
                self._last_detect_facts = dict(report.facts or {})
                self._last_detect_ok = {i.key: bool(i.ok) for i in report.items}
                self._last_detect_distro_ok = bool(report.distro_ok)
                self._apply_env_ready(report.ready)
                if hasattr(self, "_toolchain_card"):
                    self._toolchain_card.apply_report(report)
                self._append_log("==== 检测结束 ====")
                self._set_busy(False, "环境就绪" if report.ready else "环境不完整")
                if report.ready:
                    self._show_toast("环境全面检测完成：aarch64 交叉编译器与 Qt 库正常！")
                else:
                    self._show_toast("环境检测完成：部分组件缺失，请导入环境包。")

            self._ui(ui)

        threading.Thread(target=work, daemon=True).start()

    def _on_install(self, script: str) -> None:
        if self._busy:
            return
        if (
            QMessageBox.question(self, "确认", f"将以 WSL root 执行 tools/{script}，可能较久。继续？")
            != QMessageBox.StandardButton.Yes
        ):
            return
        self._show_log_tab()
        jobs.begin()
        self._set_busy(True, f"安装: {script}")

        def work() -> None:
            code = buildmod.run_install(
                script,
                distro=self._distro_text(),
                on_line=lambda line: self.sig_log.emit(line),
            )

            def done() -> None:
                msg = self._busy_result_msg(code, f"安装结束 exit={code}", "安装失败")
                if code == 0:
                    msg = "安装成功"
                self._set_busy(False, msg)
                if code not in (0, jobs.CANCELLED):
                    QMessageBox.critical(self, "安装失败", self._fail_summary_from_log())

            self._ui(done)

        threading.Thread(target=work, daemon=True).start()

    def _on_build(self) -> None:
        if self._busy:
            return
        if not self._env_ready:
            if (
                QMessageBox.question(
                    self,
                    "环境未就绪",
                    "本机交叉环境尚未就绪（类似首次需装依赖）。\n是否前往「准备环境」一键导入？",
                )
                == QMessageBox.StandardButton.Yes
            ):
                self._select_step(0)
            return
        proj = self._project_text()
        if not proj or not Path(proj).is_dir():
            QMessageBox.critical(self, "错误", "请先选择有效的源码目录")
            return
        self._refresh_build_files()
        kind, bfile = self._parse_build_combo()
        if not bfile:
            QMessageBox.critical(
                self,
                "错误",
                "该目录下未找到 .pro 或 CMakeLists.txt。\n请确认选的是工程根目录。",
            )
            return
        # 主按钮语义：交叉编译并打包；高级里若关掉打包则尊重
        do_bundle = bool(self._do_bundle)
        self._persist()
        jobs.begin()
        self._set_busy(True, "交叉编译并打包…")
        self._append_log("==== 开始交叉编译并打包 ====")

        def work() -> None:
            code = buildmod.build(
                project=proj,
                build_system=kind,
                build_file=bfile,
                app_name=self._app_name,
                out_bin=self._out_bin,
                jobs=int(self._jobs_n or 0),
                do_bundle=do_bundle,
                plugins=self._plugins,
                extra_pkgconfig=self._extra_pkg,
                extra_copy=self._extra_copy,
                use_ffmpeg=bool(self._use_ffmpeg),
                build_mode=self._build_mode,
                use_ccache=bool(self._use_ccache),
                out_dir=self._out_dir_text(),
                clean=bool(self._do_clean),
                distro=self._distro_text(),
                on_line=lambda line: self.sig_log.emit(line),
            )

            def done() -> None:
                self._append_log(f"==== 结束 exit={code} ====")
                msg = self._busy_result_msg(code, "成功", "失败")
                self._set_busy(False, msg)
                if code == 0:
                    self._after_build_ok()
                elif code != jobs.CANCELLED:
                    QMessageBox.critical(self, "编译失败", self._fail_summary_from_log())

            self._ui(done)

        threading.Thread(target=work, daemon=True).start()

    def _after_build_ok(self) -> None:
        out = self._out_dir_text()
        if out and Path(out).is_dir():
            self.ed_share_dir.setText(out)
        else:
            self._fill_share_from_project()
            out = self.ed_share_dir.text().strip() or self._out_dir_text()
        tip = "完成。"
        if out:
            tip += f"\n产物目录：\n{out}"
            try:
                tars = sorted(Path(out).glob("*_bundle.tar.gz"))
                if tars:
                    tip += f"\n运行包：{tars[-1].name}"
            except OSError:
                pass
        tip += "\n\n打开产物文件夹？"
        if QMessageBox.question(self, "交叉编译成功", tip) == QMessageBox.StandardButton.Yes:
            self._open_out()

    def _open_out(self) -> None:
        out = self._out_dir_text()
        if out and Path(out).is_dir():
            os.startfile(out)  # noqa: S606
            return
        proj = Path(self._project_text())
        name = self._app_name.strip()
        candidates = []
        if name:
            candidates.append(proj / "dist" / "arm64-kylin" / name)
        candidates += [
            proj / "dist" / "arm64-kylin",
            proj / "dist",
            proj / "bin" / "release",
            proj / "build-arm64",
            proj,
        ]
        for c in candidates:
            if c.is_dir():
                if not self._out_dir_text():
                    self.ed_out_dir.setText(str(c))
                os.startfile(str(c))  # noqa: S606
                return
        QMessageBox.information(self, "提示", "尚未找到产物文件夹（通常在工程下的 dist/arm64-kylin）")

    def _copy_log(self) -> None:
        QApplication.clipboard().setText(self._console.plain_text())
        self._status_lbl.setText("日志已复制")


def main() -> None:
    import sys

    from crosskit.resources import app_icon_path

    app = QApplication(sys.argv)
    icon_path = app_icon_path()
    if icon_path is not None:
        app.setWindowIcon(QIcon(str(icon_path)))
    apply_theme(app)
    win = MainWindow()
    if icon_path is not None:
        win.setWindowIcon(QIcon(str(icon_path)))
    win.show()
    raise SystemExit(app.exec())


if __name__ == "__main__":
    main()
