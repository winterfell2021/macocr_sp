#!/usr/bin/env python3
"""
iPhone镜像自动化控制脚本
使用OCR识别文字并模拟点击
"""

from math import e
import subprocess
import time
import pyautogui
from ocrmac import ocrmac
from Quartz import (
    CGWindowListCopyWindowInfo,
    kCGWindowListOptionOnScreenOnly,
    kCGNullWindowID
)


def get_window_info(window_name="iPhone镜像"):
    """获取指定窗口的信息"""
    window_list = CGWindowListCopyWindowInfo(
        kCGWindowListOptionOnScreenOnly,
        kCGNullWindowID
    )

    for window in window_list:
        name = window.get('kCGWindowName', '')
        owner = window.get('kCGWindowOwnerName', '')

        if window_name.lower() in name.lower() or window_name.lower() in owner.lower():
            window_id = window.get('kCGWindowNumber')
            bounds = window.get('kCGWindowBounds')

            print(f"找到窗口: {owner} - {name}")
            print(f"窗口ID: {window_id}")
            print(f"位置: x={bounds['X']}, y={bounds['Y']}")
            print(f"大小: width={bounds['Width']}, height={bounds['Height']}")

            return {
                'id': window_id,
                'x': bounds['X'],
                'y': bounds['Y'],
                'width': bounds['Width'],
                'height': bounds['Height'],
                'name': name,
                'owner': owner
            }

    print(f"未找到窗口: {window_name}")
    return None


def capture_window(window_id, output_file="temp_capture.png"):
    """截取指定窗口"""
    cmd = ['screencapture', '-l', str(window_id), '-x', output_file]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.returncode == 0


def ocr_recognize_text(image_path, use_livetext=True):
    """
    使用ocrmac进行OCR文字识别
    use_livetext: 是否使用LiveText框架（macOS Sonoma+更强大）
    """
    try:
        # 创建OCR对象，指定中文和英文
        framework = "livetext" if use_livetext else "vision"
        ocr = ocrmac.OCR(
            image_path,
            framework=framework,
            language_preference=['zh-Hans', 'en-US'],
            recognition_level='accurate'
        )

        # 执行识别
        annotations = ocr.recognize()

        text_observations = []

        for annotation in annotations:
            # ocrmac返回的数据结构: (text, confidence, [x, y, width, height])
            text_observations.append({
                'text': annotation[0],  # 识别的文字
                'confidence': annotation[1],  # 置信度
                'x': annotation[2][0],  # 左上角x坐标（相对坐标0-1）
                'y': annotation[2][1],  # 左上角y坐标（相对坐标0-1）
                'width': annotation[2][2],  # 宽度（相对）
                'height': annotation[2][3],  # 高度（相对）
            })

        return text_observations

    except Exception as e:
        print(f"OCR识别失败: {str(e)}")
        import traceback
        traceback.print_exc()
        # 如果LiveText失败，尝试使用Vision框架
        if use_livetext:
            print("尝试使用Vision框架...")
            return ocr_recognize_text(image_path, use_livetext=False)
        return []


def find_text_in_results(text_observations, target_text, fuzzy=True):
    """
    在OCR结果中查找目标文字
    支持：
    1. 精确匹配
    2. 模糊匹配
    3. 连续单字符匹配（适用于LiveText将文字拆分成单字的情况）
    """
    # 首先尝试精确匹配
    for obs in text_observations:
        if target_text in obs['text']:
            return obs

    # 尝试连续单字符匹配（LiveText经常把文字拆分成单字）
    target_chars = list(target_text)
    for i in range(len(text_observations) - len(target_chars) + 1):
        # 检查从位置i开始的连续字符是否匹配target_text
        matched = True
        for j, target_char in enumerate(target_chars):
            if text_observations[i + j]['text'].strip() != target_char:
                matched = False
                break

        if matched:
            # 找到了连续匹配！返回中间位置的观察结果作为代表
            mid_index = i + len(target_chars) // 2
            print(f"连续字符匹配到: '{target_text}' (从索引{i}到{i+len(target_chars)-1})")
            return text_observations[mid_index]

    # 如果没有精确匹配，尝试模糊匹配
    if fuzzy:
        best_match = None
        best_score = 0

        for obs in text_observations:
            # 计算匹配分数：目标文字中有多少字符出现在识别结果中
            match_count = sum(1 for char in target_text if char in obs['text'])
            score = match_count / len(target_text)

            if score > best_score and score >= 0.5:  # 至少匹配50%
                best_score = score
                best_match = obs

        if best_match:
            print(f"模糊匹配到: '{best_match['text']}' (匹配度: {best_score:.1%})")
            return best_match

    return None


def click_window_position(window_info, relative_x, relative_y):
    """
    点击窗口内的相对位置
    relative_x, relative_y: 0-1范围的相对坐标
    """
    # 计算绝对屏幕坐标
    abs_x = window_info['x'] + (relative_x * window_info['width'])
    abs_y = window_info['y'] + (relative_y * window_info['height'])

    print(f"点击位置: 屏幕坐标 ({abs_x:.0f}, {abs_y:.0f})")

    # 移动并点击
    pyautogui.click(abs_x, abs_y)
    return True


def find_closest_button(text_observations, task_text_obs, button_text="去完成"):
    """
    找到与任务文字Y坐标最接近的按钮
    text_observations: 所有OCR识别结果
    task_text_obs: 任务文字的识别结果
    button_text: 按钮文字
    """
    # 找到所有"去完成"按钮（支持连续字符匹配）
    buttons = []

    # 首先尝试精确匹配
    for obs in text_observations:
        if button_text in obs['text']:
            buttons.append(obs)

    # 如果没有精确匹配，尝试连续字符匹配
    if not buttons:
        target_chars = list(button_text)
        for i in range(len(text_observations) - len(target_chars) + 1):
            matched = True
            for j, target_char in enumerate(target_chars):
                if text_observations[i + j]['text'].strip() != target_char:
                    matched = False
                    break

            if matched:
                # 找到了连续匹配的按钮，使用中间字符的位置作为代表
                mid_index = i + len(target_chars) // 2
                buttons.append(text_observations[mid_index])

    if not buttons:
        print(f"❌ 未找到任何'{button_text}'按钮")
        return None

    print(f"找到 {len(buttons)} 个'{button_text}'按钮")

    # 计算任务文字的中心Y坐标
    task_y = task_text_obs['y'] + (task_text_obs['height'] / 2)

    # 找到Y坐标最接近的按钮
    closest_button = None
    min_distance = float('inf')

    for i, button in enumerate(buttons):
        button_y = button['y'] + (button['height'] / 2)
        distance = abs(button_y - task_y)

        print(f"  按钮 {i+1}: y={button_y:.3f}, 距离={distance:.3f}")

        if distance < min_distance:
            min_distance = distance
            closest_button = button

    if closest_button:
        print(f"✓ 选择Y坐标最接近的按钮 (距离={min_distance:.3f})")
        return closest_button

    return None


def click_button(window_info, button_obs):
    """
    点击按钮
    button_obs: 按钮的识别结果
    """
    # 计算按钮中心的相对坐标
    button_center_x = button_obs['x'] + (button_obs['width'] / 2)
    button_center_y = button_obs['y'] + (button_obs['height'] / 2)

    # 翻转Y坐标（Vision是左下角原点，屏幕是左上角原点）
    button_center_y = 1 - button_center_y

    print(f"按钮位置: x={button_obs['x']:.3f}, y={button_obs['y']:.3f}")
    print(f"按钮中心相对位置: x={button_center_x:.3f}, y={button_center_y:.3f}")

    return click_window_position(window_info, button_center_x, button_center_y)


def find_and_click_task(task_name, window_name="iPhone镜像"):
    """
    查找并点击指定任务
    """
    print(f"\n{'='*60}")
    print(f"开始查找任务: {task_name}")
    print(f"{'='*60}\n")

    # 1. 获取窗口信息
    window_info = get_window_info(window_name)
    if not window_info:
        print("❌ 无法找到窗口")
        return False

    # 2. 截取窗口
    print("\n正在截取窗口...")
    temp_file = "temp_ocr_capture.png"
    if not capture_window(window_info['id'], temp_file):
        print("❌ 截图失败")
        return False
    print("✓ 截图成功")

    # 3. OCR识别
    print("\n正在进行OCR识别...")
    text_results = ocr_recognize_text(temp_file)
    print(f"✓ 识别到 {len(text_results)} 个文字区域")

    # 4. 查找目标文字
    print(f"\n正在查找文字: '{task_name}'...")
    target = find_text_in_results(text_results, task_name)

    if not target:
        print(f"❌ 未找到文字: {task_name}")
        return False

    print(f"✓ 找到目标文字: {target['text']}")
    print(f"  置信度: {target['confidence']:.2%}")
    print(f"  Y坐标: {target['y']:.3f}")

    # 5. 使用固定X坐标和任务文字的Y坐标点击"去完成"按钮
    print("\n准备点击按钮...")
    time.sleep(0.5)  # 短暂延迟

    # "去完成"按钮的X坐标（实际测量约为0.732-0.788，中心约0.76）
    button_x = 0.760  # 修改为实际测量的中心位置

    # Y坐标计算：按钮在任务文字底部下方约0.01-0.02的位置
    # OCR的y是从底部开始的，按钮比任务低，所以OCR的y值更小
    # 转换到屏幕坐标（从顶部开始）时，需要增加偏移量
    button_y = 1 - target['y']  # 先翻转Y坐标
    button_y += 0.025  # 往下偏移（按钮在任务下方）

    print(f"任务Y(OCR): {target['y']:.3f}, 按钮Y(屏幕): {button_y:.3f}")
    print(f"按钮位置: 固定X={button_x:.3f}, Y={button_y:.3f}")

    if click_window_position(window_info, button_x, button_y):
        print("✓ 点击成功")
        return True
    else:
        print("❌ 点击失败")
        return False


def click_back_button(window_name="iPhone镜像"):
    """
    点击左上角的返回按钮 <
    使用固定位置点击
    """
    print(f"\n{'='*60}")
    print(f"点击返回按钮")
    print(f"{'='*60}\n")

    # 1. 获取窗口信息
    window_info = get_window_info(window_name)
    if not window_info:
        print("❌ 无法找到窗口")
        return False

    # 2. 使用固定的返回按钮位置（通过OpenCV模板匹配计算得出）
    back_button_x = 0.088
    back_button_y = 0.137

    print(f"返回按钮相对位置: x={back_button_x:.3f}, y={back_button_y:.3f}")

    # 3. 点击
    if click_window_position(window_info, back_button_x, back_button_y):
        print("✓ 点击返回按钮成功")
        return True
    else:
        print("❌ 点击返回按钮失败")
        return False

def click_gyg_button(window_name="iPhone镜像"):
    print(f"\n{'='*60}")
    print(f"点击固定位置")
    print(f"{'='*60}\n")

    # 1. 获取窗口信息
    window_info = get_window_info(window_name)
    if not window_info:
        print("❌ 无法找到窗口")
        return False

    # 2. 使用固定的返回按钮位置（通过OpenCV模板匹配计算得出）
    back_button_x = 0.088
    back_button_y = 0.337

    print(f"返回按钮相对位置: x={back_button_x:.3f}, y={back_button_y:.3f}")

    # 3. 点击
    if click_window_position(window_info, back_button_x, back_button_y):
        print("✓ 点击固定位置成功")
        return True
    else:
        print("❌ 点击固定位置失败")
        return False


def complete_search_task(task_name="搜一搜你心仪的宝贝", window_name="iPhone镜像"):
    """
    完成"搜一搜你心仪的宝贝"类型的任务
    流程：
    1. 点击"去完成"
    2. 等1秒，点击同样位置
    3. 等1秒，点击同样位置
    4. 等待16秒
    5. 点击第1次返回
    6. 如果识别到"继续逛"，等待3秒
    7. 点击第2次和第3次返回（每次间隔1秒）
    """
    print(f"\n{'='*60}")
    print(f"开始执行任务: {task_name}")
    print(f"{'='*60}\n")

    # 1. 找到任务并点击"去完成"按钮
    print("步骤1: 查找并点击任务...")
    if not find_and_click_task(task_name, window_name):
        print("❌ 无法找到或点击任务")
        return False

    # 获取窗口信息，用于后续点击
    window_info = get_window_info(window_name)
    if not window_info:
        print("❌ 无法获取窗口信息")
        return False

    # 记录最后点击的位置（pyautogui会记住）
    last_x, last_y = pyautogui.position()

    # 2. 等待1秒，点击同样位置
    print("\n步骤2: 等待1秒后再次点击...")
    time.sleep(1.5)
    click_gyg_button(window_name)
    print(f"✓ 点击位置: ({last_x:.0f}, {last_y:.0f})")

    # 3. 等待1秒，点击同样位置
    print("\n步骤3: 等待1秒后再次点击...")
    time.sleep(1.5)
    click_gyg_button(window_name)
    print(f"✓ 点击位置: ({last_x:.0f}, {last_y:.0f})")

    # 4. 等待16秒
    print("\n步骤4: 等待16秒...")
    for i in range(16, 0, -1):
        print(f"  剩余 {i} 秒...", end='\r')
        time.sleep(1)
    print("  ✓ 等待完成         ")

    # 5. 点击3次返回
    print("\n步骤5: 点击返回按钮 (共3次)...")
    for i in range(3):
        print(f"\n  第 {i+1} 次返回:")
        if not click_back_button(window_name):
            print(f"  ❌ 第 {i+1} 次返回失败")
            return False

        # 第一次返回后，检查是否有"继续逛"
        if i == 0:
            print("\n  检查是否出现'继续逛'...")
            time.sleep(1)  # 等待界面稳定

            # 截图并OCR识别
            temp_file = "temp_jixuguang_check.png"
            if capture_window(window_info['id'], temp_file):
                text_results = ocr_recognize_text(temp_file)

                # 查找"继续逛"
                jixuguang = find_text_in_results(text_results, "继续赚")
                if jixuguang:
                    print("  ✓ 发现'继续逛'，等待3秒...")
                    for j in range(3, 0, -1):
                        print(f"    剩余 {j} 秒...", end='\r')
                        time.sleep(1)
                    print("    ✓ 等待完成         ")
                else:
                    print("  未发现'继续逛'")

        if i < 2:  # 最后一次不需要等待
            time.sleep(1.5)

    print("\n✅ 任务完成!")
    return True


def complete_haowu_task(task_name="好物随心", window_name="iPhone镜像"):
    """
    完成"好物随心x"类型的任务（好物随心看、好物随心逛等）
    流程：
    1. 点击"去完成"
    2. 等1秒，调用 click_gyg_button
    3. 等待16秒
    4. 点击第1次返回
    5. 如果识别到"继续逛"，等待3秒
    6. 点击第2次返回
    """
    print(f"\n{'='*60}")
    print(f"开始执行任务: {task_name}")
    print(f"{'='*60}\n")

    # 1. 找到任务并点击"去完成"按钮（使用部分匹配）
    print("步骤1: 查找并点击任务...")
    if not find_and_click_task(task_name, window_name):
        print("❌ 无法找到或点击任务")
        return False

    # 获取窗口信息，用于后续截图
    window_info = get_window_info(window_name)
    if not window_info:
        print("❌ 无法获取窗口信息")
        return False

    # 2. 等待1秒，调用 click_gyg_button
    print("\n步骤2: 等待1秒后点击逛一逛...")
    time.sleep(1.5)
    click_gyg_button(window_name)

    # 3. 等待16秒
    print("\n步骤3: 等待16秒...")
    for i in range(16, 0, -1):
        print(f"  剩余 {i} 秒...", end='\r')
        time.sleep(1)
    print("  ✓ 等待完成         ")

    # 4. 点击2次返回
    print("\n步骤4: 点击返回按钮 (共2次)...")
    for i in range(2):
        print(f"\n  第 {i+1} 次返回:")
        if not click_back_button(window_name):
            print(f"  ❌ 第 {i+1} 次返回失败")
            return False

        # 第一次返回后，检查是否有"继续逛"
        if i == 0:
            print("\n  检查是否出现'继续逛'...")
            time.sleep(1)  # 等待界面稳定

            # 截图并OCR识别
            temp_file = "temp_jixuguang_check.png"
            if capture_window(window_info['id'], temp_file):
                text_results = ocr_recognize_text(temp_file)

                # 查找"继续逛"
                jixuguang = find_text_in_results(text_results, "继续赚")
                if jixuguang:
                    print("  ✓ 发现'继续逛'，等待3秒...")
                    for j in range(3, 0, -1):
                        print(f"    剩余 {j} 秒...", end='\r')
                        time.sleep(1)
                    print("    ✓ 等待完成         ")
                else:
                    print("  未发现'继续逛'")

        if i < 1:  # 最后一次不需要等待
            time.sleep(1.5)

    print("\n✅ 任务完成!")
    return True


def complete_haowu_chenjin_task(task_name="好物沉浸看", window_name="iPhone镜像"):
    """
    完成"好物沉浸看"类型的任务
    流程：
    1. 点击"去完成"
    2. 等待16秒
    3. 点击1次返回
    """
    print(f"\n{'='*60}")
    print(f"开始执行任务: {task_name}")
    print(f"{'='*60}\n")

    # 1. 找到任务并点击"去完成"按钮
    print("步骤1: 查找并点击任务...")
    if not find_and_click_task(task_name, window_name):
        print("❌ 无法找到或点击任务")
        return False

    # 2. 等待16秒
    print("\n步骤2: 等待16秒...")
    for i in range(16, 0, -1):
        print(f"  剩余 {i} 秒...", end='\r')
        time.sleep(1)
    print("  ✓ 等待完成         ")

    # 3. 点击1次返回
    print("\n步骤3: 点击返回按钮...")
    if not click_back_button(window_name):
        print("  ❌ 返回失败")
        return False

    print("\n✅ 任务完成!")
    return True


def complete_kankan_task(task_name="看看", window_name="iPhone镜像"):
    """
    完成"看看"开头的任务（与好物随心逛处理方式一致）
    流程：
    1. 点击"去完成"
    2. 等1秒，调用 click_gyg_button
    3. 等待16秒
    4. 点击2次返回（每次间隔1秒）
    """
    print(f"\n{'='*60}")
    print(f"开始执行任务: {task_name}")
    print(f"{'='*60}\n")

    # 1. 找到任务并点击"去完成"按钮
    print("步骤1: 查找并点击任务...")
    if not find_and_click_task(task_name, window_name):
        print("❌ 无法找到或点击任务")
        return False

    # 2. 等待1秒，调用 click_gyg_button
    print("\n步骤2: 等待1秒后点击逛一逛...")
    time.sleep(1.5)
    click_gyg_button(window_name)

    # 3. 等待16秒
    print("\n步骤3: 等待16秒...")
    for i in range(16, 0, -1):
        print(f"  剩余 {i} 秒...", end='\r')
        time.sleep(1)
    print("  ✓ 等待完成         ")

    # 4. 点击2次返回
    print("\n步骤4: 点击返回按钮 (共2次)...")
    for i in range(2):
        print(f"\n  第 {i+1} 次返回:")
        if not click_back_button(window_name):
            print(f"  ❌ 第 {i+1} 次返回失败")
            return False
        if i < 1:  # 最后一次不需要等待
            time.sleep(1.5)

    print("\n✅ 任务完成!")
    return True


def check_and_execute_tasks(window_name="iPhone镜像"):
    """
    检查界面上是否有可执行的任务，并自动执行
    优先级：
    1. 搜一搜你心仪的宝贝
    2. 好物沉浸看
    3. 看看开头的任务
    4. 好物随心逛
    """
    print(f"\n{'='*60}")
    print("检查界面上的可执行任务")
    print(f"{'='*60}\n")

    # 1. 获取窗口信息
    window_info = get_window_info(window_name)
    if not window_info:
        print("❌ 无法找到窗口")
        return False

    # 2. 截取窗口
    print("正在截取窗口...")
    temp_file = "temp_task_check.png"
    if not capture_window(window_info['id'], temp_file):
        print("❌ 截图失败")
        return False
    print("✓ 截图成功")

    # 3. OCR识别
    print("\n正在进行OCR识别...")
    text_results = ocr_recognize_text(temp_file)
    print(f"✓ 识别到 {len(text_results)} 个文字区域")

    # 4. 检查是否有"搜一搜你心仪的宝贝"任务
    print("\n正在查找'搜一搜你心仪的宝贝'任务...")
    search_task = find_text_in_results(text_results, "搜一搜你心仪的宝贝")

    if search_task:
        print("✓ 找到'搜一搜你心仪的宝贝'任务，开始执行...")
        return complete_search_task("搜一搜你心仪的宝贝", window_name)

    print("未找到'搜一搜你心仪的宝贝'任务")

    # 5. 检查是否有"好物沉浸看"任务
    print("\n正在查找'好物沉浸看'任务...")
    chenjin_task = find_text_in_results(text_results, "好物沉浸看")

    if chenjin_task:
        print("✓ 找到'好物沉浸看'任务，开始执行...")
        return complete_haowu_chenjin_task("好物沉浸看", window_name)

    print("未找到'好物沉浸看'任务")

    # 6. 检查是否有"看看"开头的任务
    print("\n正在查找'看看'开头的任务...")
    kankan_task = None

    # 首先尝试精确匹配
    for obs in text_results:
        if obs['text'].startswith("看看"):
            kankan_task = obs
            print(f"✓ 找到任务: {obs['text']}")
            break

    # 如果没有精确匹配，尝试连续字符匹配
    if not kankan_task:
        for i in range(len(text_results) - 1):
            # 检查连续两个"看"字（OCR可能拆分）
            if (text_results[i]['text'].strip() == "看" and
                text_results[i + 1]['text'].strip() == "看"):
                # 检查Y坐标是否接近（在同一行）
                y_diff = abs(text_results[i]['y'] - text_results[i + 1]['y'])
                if y_diff < 0.01:  # Y坐标差异小于0.01认为在同一行
                    # 找到了"看看"，构建完整任务名称
                    # 继续向后查找同一行的其他字符
                    task_chars = ["看", "看"]
                    j = i + 2
                    current_y = text_results[i]['y']

                    # 查找同一行的后续字符，直到遇到"（"或者Y坐标有明显变化
                    while j < len(text_results):
                        y_diff = abs(text_results[j]['y'] - current_y)
                        if y_diff > 0.01:  # Y坐标变化太大，不在同一行
                            break
                        if text_results[j]['text'].strip() == "（":
                            break
                        task_chars.append(text_results[j]['text'].strip())
                        j += 1

                    task_name = "".join(task_chars)
                    print(f"连续字符匹配到: '{task_name}' (从索引{i}到{j-1})")
                    kankan_task = text_results[i]
                    break

    if kankan_task:
        # 如果找到了任务，使用"看看"作为任务名称来执行
        return complete_kankan_task("看看", window_name)

    print("未找到'看看'开头的任务")

    # 7. 检查是否有"好物随心逛"任务
    print("\n正在查找'好物随心逛'任务...")
    haowu_task = find_text_in_results(text_results, "好物随心逛")

    if haowu_task:
        print("✓ 找到'好物随心逛'任务，开始执行...")
        return complete_haowu_task("好物随心逛", window_name)

    print("未找到'好物随心逛'任务")

    print("\n❌ 没有找到可执行的任务")
    return False


def main():
    """主函数"""    
    result = True
    while result:
        result = check_and_execute_tasks()

        if result:
            print(f"\n{'='*60}")
            print("✅ 任务执行成功！")
            print(f"{'='*60}")
        else:
            print(f"\n{'='*60}")
            print("❌ 没有找到或执行任务失败！")
            print(f"{'='*60}")
            break
        time.sleep(1.5)


if __name__ == "__main__":
    main()
