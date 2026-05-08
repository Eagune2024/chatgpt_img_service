"""TMWebDriver浏览器生图核心逻辑"""
import sys
import os
import time
import json
import requests
import base64
from typing import Optional

sys.path.insert(0, '/Users/eagune/Documents/GenericAgent')
from TMWebDriver import TMWebDriver

import config


class ImageGenerator:
    def __init__(self):
        self.driver: Optional[TMWebDriver] = None
        self.session_id: Optional[str] = None

    def init_driver(self):
        """初始化TMWebDriver连接"""
        print("[ImageGenerator] 初始化TMWebDriver...")
        self.driver = TMWebDriver()
        time.sleep(3)  # 等待WS服务启动
        print("[ImageGenerator] TMWebDriver已启动")

    def find_chatgpt_session(self) -> bool:
        """查找ChatGPT会话"""
        if not self.driver:
            self.init_driver()

        # 优先使用TMWebDriver内置方法查找 (返回 [(id, info), ...])
        matched = self.driver.find_session('chatgpt.com')
        if matched:
            self.session_id = matched[0][0]
            print(f"[ImageGenerator] 找到ChatGPT会话: {self.session_id}")
            return True

        # 兼容备用逻辑：遍历所有session
        sessions = self.driver.get_all_sessions()
        if isinstance(sessions, list):
            sessions = {s.get('id', str(i)): s for i, s in enumerate(sessions)}
            
        for sid, info in sessions.items():
            url = info.get('url', '') if isinstance(info, dict) else ''
            if 'chatgpt.com' in url:
                self.session_id = sid
                print(f"[ImageGenerator] 找到ChatGPT会话(备用): {sid} ({url})")
                return True

        print("[ImageGenerator] 未找到ChatGPT会话，请先在浏览器打开chatgpt.com")
        return False

    def generate_image(self, prompt: str, task_id: str = "") -> Optional[str]:
        """
        执行生图流程
        返回: 图片本地路径 或 None
        """
        if not self.driver:
            self.init_driver()
        if not self.session_id:
            if not self.find_chatgpt_session():
                return None

        try:
            # 1. 导航到ChatGPT
            self._navigate_to_chatgpt()

            # 2. 输入提示词
            self._input_prompt(prompt)

            # 3. 点击发送
            self._click_send()

            # 4. 等待生成完成
            image_url = self._wait_for_image()
            if not image_url:
                print(f"[ImageGenerator][{task_id}] 等待图片超时")
                return None

            # 5. 下载图片
            local_path = self._download_image(image_url, task_id)
            return local_path

        except Exception as e:
            print(f"[ImageGenerator][{task_id}] 生图异常: {e}")
            import traceback
            traceback.print_exc()
            return None

    def _navigate_to_chatgpt(self):
        """导航到ChatGPT并点击新聊天"""
        js = f"""
        (async () => {{
            if (window.location.hostname !== 'chatgpt.com') {{
                window.location.href = '{config.CHATGPT_URL}';
                return {{navigating: true}};
            }}
            // 尝试点击新聊天按钮
            const newChatBtn = document.querySelector('a[href="/"]');
            if (newChatBtn) {{
                newChatBtn.click();
                return {{newChat: true}};
            }}
            return {{ok: true}};
        }})()
        """
        self.driver.execute_js(js, timeout=10, session_id=self.session_id)
        time.sleep(2)

    def _input_prompt(self, prompt: str):
        """在textarea输入提示词"""
        # 转义prompt中的引号
        escaped_prompt = prompt.replace('\\', '\\\\').replace("'", "\\'").replace('"', '\\"').replace('\n', '\\n')

        js = f"""
        (() => {{
            const textarea = document.querySelector('#prompt-textarea') || document.querySelector('textarea');
            if (!textarea) return {{error: '找不到输入框'}};
            textarea.focus();
            textarea.innerText = "{escaped_prompt}";
            textarea.dispatchEvent(new Event('input', {{bubbles: true}}));
            textarea.dispatchEvent(new Event('change', {{bubbles: true}}));
            return {{ok: true, value: textarea.innerText}};
        }})()
        """
        result = self.driver.execute_js(js, timeout=10, session_id=self.session_id)
        print(f"[ImageGenerator] 输入结果: {result}")
        time.sleep(1)

    def _click_send(self):
        """点击发送按钮"""
        js = """
        (() => {
            const btn = document.querySelector('#composer-submit-button') ||
                        document.querySelector('button[data-testid]') ||
                        document.querySelector('button[class*="submit"]');
            if (!btn) return {error: '找不到发送按钮'};
            if (btn.disabled || btn.getAttribute('aria-disabled') === 'true') {
                return {disabled: true};
            }
            btn.click();
            return {clicked: true};
        })()
        """
        result = self.driver.execute_js(js, timeout=10, session_id=self.session_id)
        print(f"[ImageGenerator] 发送结果: {result}")

    def _wait_for_image(self, timeout: int = None) -> Optional[str]:
        """等待图片生成，返回图片URL"""
        timeout = timeout or config.IMAGE_GEN_TIMEOUT
        start = time.time()
        print(f"[ImageGenerator] 等待图片生成，超时{timeout}s...")

        while time.time() - start < timeout:
            js = """
            (() => {
                try {
                    // 方案1: 直接查找src包含estuary的img(最精准)
                    const estuaryImgs = document.querySelectorAll('img[src*="estuary"]');
                    if (estuaryImgs.length > 0) {
                        const img = estuaryImgs[0];
                        return JSON.stringify({hasImage: true, src: img.src, width: img.naturalWidth || 1024, height: img.naturalHeight || 1024, type: 'estuary'});
                    }

                    // 方案2: 查找div[id^="image-"]下的img
                    const imageDivs = document.querySelectorAll('div[id^="image-"]');
                    for (const div of imageDivs) {
                        const img = div.querySelector('img');
                        if (img && img.src && img.src.length > 50) {
                            return JSON.stringify({hasImage: true, src: img.src, width: img.naturalWidth || 1024, height: img.naturalHeight || 1024, type: 'image-div'});
                        }
                    }

                    // 方案3: 查找alt包含"已生成图片"的img
                    const altImg = document.querySelector('img[alt*="已生成图片"]');
                    if (altImg && altImg.src) {
                        return JSON.stringify({hasImage: true, src: altImg.src, width: altImg.naturalWidth || 1024, height: altImg.naturalHeight || 1024, type: 'alt'});
                    }

                    // 方案4: 在main中查找src长度>100的img(排除图标头像)
                    const mainEl = document.querySelector('main');
                    if (mainEl) {
                        const allImgs = mainEl.querySelectorAll('img');
                        for (const img of allImgs) {
                            if (img.src && img.src.length > 100 && img.naturalWidth > 100) {
                                return JSON.stringify({hasImage: true, src: img.src, width: img.naturalWidth, height: img.naturalHeight, type: 'main-fallback'});
                            }
                        }
                    }

                    return JSON.stringify({hasImage: false, loading: false, imgCount: document.querySelectorAll('img').length});
                } catch(e) {
                    return JSON.stringify({hasImage: false, loading: false, error: e.message});
                }
            })()
            """
            try:
                raw = self.driver.execute_js(js, timeout=5, session_id=self.session_id)
                print(f"[ImageGenerator] 原始返回值: {raw}")  # 调试输出
                
                # TMWebDriver.execute_js 返回 {'data': <JS返回值>}
                data = raw.get('data') if isinstance(raw, dict) else raw
                
                # 解析JSON字符串
                if isinstance(data, str):
                    try:
                        data = json.loads(data)
                    except:
                        pass
                
                print(f"[ImageGenerator] 解析后数据: {data}")
                
                if isinstance(data, dict) and data.get('hasImage'):
                    print(f"[ImageGenerator] 找到图片: {data['src'][:80]}...")
                    return data['src']
                elif isinstance(data, dict):
                    status = "生成中" if data.get('loading') else "检测中"
                    print(f"[ImageGenerator] {status}... ({int(time.time()-start)}s)")
            except Exception as e:
                print(f"[ImageGenerator] 检测异常: {e}")

            time.sleep(3)

        print(f"[ImageGenerator] 等待超时({timeout}s)")
        return None

    def _download_image(self, image_url: str, task_id: str) -> Optional[str]:
        """通过浏览器JS获取图片base64并保存到本地（绕过403认证）"""
        if not image_url or not image_url.startswith('http'):
            print(f"[ImageGenerator] 无效的图片URL: {image_url}")
            return None

        try:
            filename = f"img_{task_id}_{int(time.time())}.png"
            filepath = os.path.join(config.OUTPUT_DIR, filename)

            print(f"[ImageGenerator] 通过JS获取图片base64...")
            
            # 使用JS创建Image并转base64（在已认证的浏览器环境中）
            js = f"""
            (() => {{
                return new Promise((resolve) => {{
                    const img = new Image();
                    img.crossOrigin = 'anonymous';
                    img.onload = () => {{
                        try {{
                            const canvas = document.createElement('canvas');
                            canvas.width = img.naturalWidth;
                            canvas.height = img.naturalHeight;
                            const ctx = canvas.getContext('2d');
                            ctx.drawImage(img, 0, 0);
                            const dataURL = canvas.toDataURL('image/png');
                            resolve({{success: true, data: dataURL}});
                        }} catch(e) {{
                            resolve({{success: false, error: 'Canvas tainted: ' + e.message}});
                        }}
                    }};
                    img.onerror = () => resolve({{success: false, error: 'Image load failed'}});
                    img.src = '{image_url}';
                }})
            }})()
            """
            
            raw = self.driver.execute_js(js, timeout=30, session_id=self.session_id)
            print(f"[ImageGenerator] JS返回值: {raw}")
            
            data = raw.get('data') if isinstance(raw, dict) else raw
            if isinstance(data, str):
                data = json.loads(data)
            
            if data.get('success'):
                base64_str = data['data']
                # 去掉 data:image/png;base64, 前缀
                if ',' in base64_str:
                    base64_str = base64_str.split(',')[1]
                
                img_bytes = base64.b64decode(base64_str)
                with open(filepath, 'wb') as f:
                    f.write(img_bytes)
                
                print(f"[ImageGenerator] 图片已保存: {filepath} ({len(img_bytes)} bytes)")
                return filepath
            else:
                print(f"[ImageGenerator] JS获取失败: {data.get('error')}")
                # 备用方案：尝试带cookie下载
                return self._download_with_cookies(image_url, task_id)

        except Exception as e:
            print(f"[ImageGenerator] 下载异常: {e}")
            return self._download_with_cookies(image_url, task_id)
    
    def _download_with_cookies(self, image_url: str, task_id: str) -> Optional[str]:
        """备用方案：从浏览器获取cookie后下载"""
        try:
            filename = f"img_{task_id}_{int(time.time())}.png"
            filepath = os.path.join(config.OUTPUT_DIR, filename)
            
            print(f"[ImageGenerator] 尝试带cookie下载...")
            
            # 获取浏览器cookie
            js = """
            (() => {
                const cookies = document.cookie;
                return JSON.stringify({cookies: cookies});
            })()
            """
            raw = self.driver.execute_js(js, timeout=5, session_id=self.session_id)
            data = raw.get('data') if isinstance(raw, dict) else raw
            if isinstance(data, str):
                data = json.loads(data)
            
            cookie_str = data.get('cookies', '')
            print(f"[ImageGenerator] 获取到cookie长度: {len(cookie_str)}")
            
            headers = {
                'Cookie': cookie_str,
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)',
                'Referer': 'https://chatgpt.com/'
            }
            
            resp = requests.get(image_url, headers=headers, timeout=30)
            resp.raise_for_status()
            
            with open(filepath, 'wb') as f:
                f.write(resp.content)
            
            print(f"[ImageGenerator] 图片已保存(cookies): {filepath}")
            return filepath
            
        except Exception as e:
            print(f"[ImageGenerator] 带cookie下载也失败: {e}")
            return None
