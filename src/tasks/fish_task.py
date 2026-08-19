import threading
import time

import pythoncom

from config import FISH_DATA
from ui.log_box import log_box
from utils.consts import app_global
from utils.fun import focus_monitor
from utils.mouse_operate import (
    abs_click_enter,
    hold_key,
    press_key,
)
from utils.rapid_ocr import ocr
from utils.screenshot import screen_screenshot
from utils.setting import cfg
from utils.store import state
from utils.template_match import (
    check_away,
    check_fish_a,
    check_fish_d,
    check_fish_f,
    check_fish_rod,
    check_fishing_rod_exit,
)
from utils.window_control import focus_game_window


class FishingBot:
    def __init__(self) -> None:
        super().__init__()
        self.state = state
        """全局状态"""
        self.msg_queue = app_global.msg_queue
        """消息队列"""
        self._thread = threading.Thread(target=self.run_fishing_loop, daemon=True)
        """鱼竿循环线程"""
        self.ocr = ocr
        """OCR识别"""
        self.event_global = app_global
        """全局事件"""
        self.log_box = log_box
        """日志框"""
        self._thread_focus_monitor = threading.Thread(target=focus_monitor, daemon=True)
        """窗口监控线程"""
        self.success_fish = {}
        """成功钓到的鱼"""
        self.is_fishing = threading.Event()
        """是否正在钓鱼"""
        self.is_fish = threading.Event()
        """是否有鱼"""

    def quick_check_fishing(self) -> bool:
        """轻量检测是否处于鱼竿模式"""
        img = screen_screenshot(FISH_DATA["FISH_ROD"])
        resutl = check_fishing_rod_exit(img)
        return resutl

    def format_tag(self, tag: str) -> int | None:
        """格式化道具键位"""
        if tag in ("4", "5", "6", "7", "8", "9"):
            return int(tag) - 3
        elif tag == "0":
            return 7
        elif tag == "-":
            return 8
        else:
            return None

    def try_enter_fishing_mode(self) -> bool | None:
        """循环切换指定道具键位，尝试进入鱼竿模式"""
        keyword_fish = self.state.tags
        keyword_fish_len = len(keyword_fish)
        if keyword_fish_len == 0:
            print("请先设置鱼竿键位")
            return False
        t1 = 0
        t2 = 0
        for i, tag in enumerate(keyword_fish):
            if self.event_global.is_stopped():
                return
            if self.event_global.is_paused():
                self.event_global.wait_if_paused()
                continue

            t = self.format_tag(tag)
            if t is None:
                continue
            rl = FISH_DATA["ROD_LIST"]
            ml1, ml2 = FISH_DATA["ML1"], FISH_DATA["ML2"]
            w = rl["width"]
            if t % 2 == 0:
                t2 += ml2
            else:
                t1 += ml1

            left = rl["left"] + (t - 1) * w + t1 + t2

            rod_img_xy = {
                "left": left,
                "top": rl["top"],
                "width": w,
                "height": rl["height"],
            }

            rod_img = screen_screenshot(rod_img_xy)
            if rod_img is None:
                continue
            if rod_img is None:
                continue
            fish_rod = check_fish_rod(rod_img)
            if fish_rod:
                press_key(str(tag))
                t2 = self.event_global.sleep(2)
                if t2 == "paused":
                    self.event_global.wait_if_paused()
                    continue
                elif t2 == "stop":
                    return
                return
            if i + 1 == keyword_fish_len:
                tip = f"已遍历 {str(keyword_fish)!s} 所有道具，无可用鱼竿！耐久耗尽或未携带"
                self.msg_queue.put({"type": "fish_stop", "data": {"msg": tip}})
                # 所有鱼竿失效，弹窗退出程序
                self.request_stop()
                pythoncom.CoInitialize()
                focus_game_window("AstrvisReel")

    def single_fish_task(self):
        is_fishing_image_1 = screen_screenshot(FISH_DATA["IS_FISHING_1_AREA"])
        if is_fishing_image_1 is None:
            return
        is_fishing, _ = self.ocr.recognize_image(
            is_fishing_image_1,
            FISH_DATA["IS_FISHING_NAMES"],
            FISH_DATA["IS_FISHING_1_AREA"],
        )
        if is_fishing:
            self.is_fishing.set()
            fish_th = threading.Thread(target=self.stop_fishing, daemon=True)
            fish_th.start()
            while self.is_fishing.is_set():
                if self.event_global.is_stopped():
                    return
                if self.event_global.is_paused():
                    self.event_global.wait_if_paused()
                    continue
                is_exist_images = screen_screenshot(FISH_DATA["IS_FISHING_1_AREA"])
                if is_exist_images is None:
                    continue
                is_exist, _ = self.ocr.recognize_image(
                    is_exist_images,
                    FISH_DATA["EXIST_NAMES"],
                    FISH_DATA["IS_FISHING_1_AREA"],
                )

                if is_exist:
                    abs_click_enter()
                    self.is_fish.set()
                    stop_fish_th = threading.Thread(
                        target=self.detection_fishing, daemon=True
                    )
                    stop_fish_th.start()
                    while self.is_fish.is_set():
                        if self.event_global.is_stopped():
                            return
                        if self.event_global.is_paused():
                            self.event_global.wait_if_paused()
                            continue
                        self.reel_in()
                        time.sleep(0.1)

        else:
            self.is_fish.clear()
            self.is_fishing.clear()
            abs_click_enter(1)
            t2 = self.event_global.sleep(3)
            if t2 == "paused":
                self.event_global.wait_if_paused()
                return
            elif t2 == "stop":
                return

    def reel_in(self):
        """收线"""
        a_image = screen_screenshot(FISH_DATA["FISH_A"])
        d_image = screen_screenshot(FISH_DATA["FISH_D"])
        if a_image is None or d_image is None:
            return
        fish_a = check_fish_a(a_image)
        fish_d = check_fish_d(d_image)
        if fish_a:
            hold_key("a", 3)
        elif fish_d:
            hold_key("d", 3)

    def detection_fishing(self):
        """钓鱼"""
        while self.is_fish.is_set():
            if self.event_global.is_stopped():
                return
            if self.event_global.is_paused():
                self.event_global.wait_if_paused()
                continue
            """ 检测鱼类型 """
            fish_type_img = screen_screenshot(FISH_DATA["FISH_TYPE_AREA"])
            if fish_type_img is None:
                return
            is_exit, _ = self.ocr.recognize_image(
                fish_type_img,
                FISH_DATA["FISH_TYPE_DATA_NAMES"],
                FISH_DATA["FISH_TYPE_AREA"],
            )
            if is_exit:
                press_key("esc")
                self.is_fish.clear()
                self.is_fishing.clear()
                break

            """ 检测钓鱼成功 """
            success_image = screen_screenshot(FISH_DATA["FISH_F"])
            if success_image is None:
                continue
            is_success = check_fish_f(success_image)
            if is_success:
                self.get_success_fish()

            time.sleep(0.1)

    def get_success_fish(self):
        check_result_img = screen_screenshot(FISH_DATA["SCUSSS_FISH_AREA"])
        if check_result_img is None:
            return
        total = len(FISH_DATA["FISH_NAMES"])
        isF = False
        for idx, f_n in enumerate(FISH_DATA["FISH_NAMES"]):
            is_exit, _ = self.ocr.recognize_image(
                check_result_img,
                f_n,
                self.ocr.XY_TYPE(**FISH_DATA["SCUSSS_FISH_AREA"]),
            )
            f_data = self.success_fish.get(f_n[0], 0)

            if is_exit:
                self.success_fish[f_n[0]] = f_data + 1
                isF = True
            if idx == total - 1 and not isF:
                self.success_fish["其他鱼"] = 1
        parts = [f"{k}:{v}条" for k, v in self.success_fish.items()]
        msg = "，".join(parts)
        self.msg_queue.put({"type": "fish_sucess", "data": {"msg": msg}})
        while self.is_fish.is_set():
            if self.event_global.is_stopped():
                return
            if self.event_global.is_paused():
                self.event_global.wait_if_paused()
                continue
            time.sleep(0.1)
            press_key("f")

    def stop_fishing(self):
        """停止钓鱼"""
        while self.is_fishing.is_set():
            if self.event_global.is_stopped():
                return
            if self.event_global.is_paused():
                self.event_global.wait_if_paused()
                continue
            is_fishing_image = screen_screenshot(FISH_DATA["IS_FISHING_2_AREA"])
            if is_fishing_image is None:
                return
            is_exit, _ = self.ocr.recognize_image(
                is_fishing_image,
                FISH_DATA["IS_EXIT_NAMES"],
                FISH_DATA["IS_FISHING_2_AREA"],
            )
            if is_exit:
                self.is_fish.clear()
                self.is_fishing.clear()
                break

    def run_fishing_loop(self):
        """主循环：耐久耗尽自动换鱼竿，无限挂机"""

        # 先重置鼠标状态，防止卡死按住
        while True:
            if self.event_global.is_stopped():
                return
            if self.event_global.is_paused():
                self.event_global.wait_if_paused()
                continue

            if self.quick_check_fishing():
                # print("--- 鱼竿模式 ---")
                self.single_fish_task()
            else:
                # print("⚠️ 已退出垂钓，重新切换鱼竿进入")
                self.try_enter_fishing_mode()
                # pass

            self.away()
            time.sleep(0.3)

    def request_stop(self) -> None:
        """彻底停止（不可逆）"""
        self.event_global.set_stopped()
        self.msg_queue.put({"type": "fish_stop", "data": {"msg": "已停止钓鱼"}})
        thread = getattr(self, "_thread", None)
        thread2 = getattr(self, "_thread_focus_monitor", None)
        if thread2 is not None and thread2.is_alive():
            try:
                thread2.join(timeout=2)
            except RuntimeError as e:
                # 兜底捕获极端并发情况下的 "cannot join thread before it is started"
                print(f"[Warning] Join skipped due to race condition: {e}")

        if thread is not None and thread.is_alive():
            try:
                thread.join(timeout=2)
            except RuntimeError as e:
                # 兜底捕获极端并发情况下的 "cannot join thread before it is started"
                print(f"[Warning] Join skipped due to race condition: {e}")

    def request_start(self) -> None:
        """启动"""
        self.init_status()
        if not self.ocr.loaded:
            self.log_box.add_log("等待初始化。。。")
            return
        key_fish = self.state.tags
        if len(key_fish) < 1:
            self.log_box.add_log("请先设置鱼竿键位")
            return

        self.event_global.set_running()

        hwnd = focus_game_window(cfg["GAME_WINDOW_KEY"])
        if hwnd is not None:
            self.state.hwnd = hwnd

            if (
                not hasattr(self, "_thread")
                or self._thread is None
                or not self._thread.is_alive()
            ):
                self._thread = threading.Thread(
                    target=self.run_fishing_loop, daemon=True
                )
                self._thread.start()

            if (
                not hasattr(self, "_thread_focus_monitor")
                or self._thread_focus_monitor is None
                or not self._thread_focus_monitor.is_alive()
            ):
                self._thread_focus_monitor = threading.Thread(
                    target=focus_monitor, daemon=True
                )
                self._thread_focus_monitor.start()

            self.log_box.add_log("开始钓鱼")

        else:
            self.log_box.add_log("未找到游戏窗口，请检查窗口关键字配置")
            self.request_stop()

    def away(self):
        """检测掉线"""
        away_xy = FISH_DATA["AWAY_AREA"]
        away_img = screen_screenshot(away_xy)
        is_away = check_away(away_img)
        if is_away:
            press_key("f")

    def init_status(self) -> None:
        """初始化状态"""
        self.success_fish = {}
        self.is_fish.clear()
        self.is_fishing.clear()
