#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Slide Manager Module
スライドショーの管理と画像フレーム生成
"""

import gi
gi.require_version('Gst', '1.0')
from gi.repository import Gst

import threading
import time
import logging
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps
import numpy as np
import json
import hashlib

logger = logging.getLogger(__name__)


class SlideManager:
    """スライドショー管理クラス"""
    
    def __init__(self, config, images_json_path='data/images.json'):
        """
        初期化
        
        Args:
            config: 設定辞書
            images_json_path: 画像データベースのパス
        """
        self.config = config
        self.images_json_path = Path(images_json_path)
        self.images_data = self._load_images_data()
        self.current_index = 0
        self.current_image_name = None
        self.remaining_seconds = 0
        self.appsrc_list = []
        self.running = False
        self.thread = None
        self.lock = threading.Lock()
        
    def _load_images_data(self):
        """画像データベースを読み込み"""
        try:
            if self.images_json_path.exists():
                with open(self.images_json_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    logger.info(f"画像データ読み込み: {len(data.get('images', []))}枚")
                    return data
            else:
                logger.warning("images.jsonが見つかりません。空のデータで初期化します")
                return {"images": [], "version": 1, "last_updated": None, "backup": None}
        except Exception as e:
            logger.error(f"画像データ読み込みエラー: {e}")
            return {"images": [], "version": 1, "last_updated": None, "backup": None}
            
    def reload_images(self):
        """画像データベースを再読み込み"""
        with self.lock:
            self.images_data = self._load_images_data()
            self.current_index = 0
            logger.info("画像データを再読み込みしました")
            
    def connect_appsrc(self, appsrc):
        """GStreamer appsrcを接続"""
        with self.lock:
            if appsrc not in self.appsrc_list:
                self.appsrc_list.append(appsrc)
                logger.info(f"appsrc接続: 合計{len(self.appsrc_list)}個")
                
    def start(self):
        """スライドショー開始"""
        if self.running:
            logger.warning("スライドマネージャーは既に実行中です")
            return
            
        self.running = True
        self.thread = threading.Thread(target=self._slide_loop, daemon=True)
        self.thread.start()
        logger.info("スライドマネージャー開始")
        
    def stop(self):
        """スライドショー停止"""
        self.running = False
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=5)
        logger.info("スライドマネージャー停止")
        
    def _slide_loop(self):
        """スライドショーのメインループ"""
        fps = self.config['video']['fps']
        frame_duration = 1.0 / fps
        
        while self.running:
            try:
                # 画像リスト取得
                images = self._get_active_images()
                
                if not images:
                    # 画像がない場合は「No Image」を表示
                    self._display_no_image(frame_duration)
                    time.sleep(1)
                    continue
                    
                # 現在の画像を取得
                if self.current_index >= len(images):
                    self.current_index = 0
                    
                image_info = images[self.current_index]
                duration = image_info.get('duration') or self.config['slideshow']['default_duration']
                
                # 画像を読み込んで処理
                frame = self._prepare_frame(image_info)
                
                if frame is None:
                    # 画像読み込み失敗時はスキップ
                    logger.error(f"画像読み込み失敗: {image_info.get('filename')}")
                    self.current_index += 1
                    continue
                    
                # 指定時間分フレームを送信
                self.current_image_name = image_info.get('filename')
                frames_to_send = int(duration * fps)
                
                for i in range(frames_to_send):
                    if not self.running:
                        break
                        
                    self.remaining_seconds = duration - (i / fps)
                    self._send_frame(frame)
                    time.sleep(frame_duration)
                    
                # 次の画像へ
                self.current_index += 1
                
            except Exception as e:
                logger.error(f"スライドループエラー: {e}", exc_info=True)
                time.sleep(1)
                
    def _get_active_images(self):
        """アクティブな画像リストを取得"""
        with self.lock:
            images = self.images_data.get('images', [])
            # enabledがTrueの画像のみ、順序でソート
            active = [img for img in images if img.get('enabled', True)]
            active.sort(key=lambda x: x.get('order', 0))
            return active
            
    def _prepare_frame(self, image_info):
        """フレーム画像を準備"""
        try:
            # 画像パス
            image_path = Path(self.config['images']['upload_dir']) / image_info['filename']
            
            if not image_path.exists():
                logger.error(f"画像ファイルが見つかりません: {image_path}")
                return None
                
            # 画像を開く
            img = Image.open(image_path)
            
            # EXIF回転情報を適用
            img = ImageOps.exif_transpose(img)
            
            # RGBに変換（透過PNGは黒背景で合成）
            if img.mode == 'RGBA':
                background = Image.new('RGB', img.size, (0, 0, 0))
                background.paste(img, mask=img.split()[3])
                img = background
            elif img.mode != 'RGB':
                img = img.convert('RGB')
                
            # リサイズ
            width, height = self._get_resolution()
            fit_mode = image_info.get('fit_mode', self.config['slideshow']['default_fit_mode'])
            img = self._resize_image(img, width, height, fit_mode)
            
            # テロップ追加
            if self.config['caption']['enabled']:
                caption_text = image_info.get('caption', '')
                if caption_text:
                    img = self._add_caption(img, caption_text)
                    
            return img
            
        except Exception as e:
            logger.error(f"フレーム準備エラー: {e}", exc_info=True)
            return None
            
    def _get_resolution(self):
        """解像度を取得"""
        resolution = self.config['video']['resolution']
        if resolution == "720p":
            return (1280, 720)
        elif resolution == "1080p":
            return (1920, 1080)
        else:
            return (1920, 1080)
            
    def _resize_image(self, img, target_width, target_height, fit_mode):
        """画像をリサイズ"""
        if fit_mode == 'center':
            # 等倍で中央配置
            canvas = Image.new('RGB', (target_width, target_height), (0, 0, 0))
            x = (target_width - img.width) // 2
            y = (target_height - img.height) // 2
            canvas.paste(img, (x, y))
            return canvas
            
        elif fit_mode == 'fill':
            # トリミングして全画面
            img_aspect = img.width / img.height
            target_aspect = target_width / target_height
            
            if img_aspect > target_aspect:
                # 横長画像
                new_height = target_height
                new_width = int(new_height * img_aspect)
            else:
                # 縦長画像
                new_width = target_width
                new_height = int(new_width / img_aspect)
                
            img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
            
            # 中央をクロップ
            left = (new_width - target_width) // 2
            top = (new_height - target_height) // 2
            img = img.crop((left, top, left + target_width, top + target_height))
            return img
            
        else:  # fit（デフォルト）
            # アスペクト比を保持して黒帯あり
            img.thumbnail((target_width, target_height), Image.Resampling.LANCZOS)
            canvas = Image.new('RGB', (target_width, target_height), (0, 0, 0))
            x = (target_width - img.width) // 2
            y = (target_height - img.height) // 2
            canvas.paste(img, (x, y))
            return canvas
            
    def _add_caption(self, img, text):
        """テロップを追加"""
        try:
            draw = ImageDraw.Draw(img, 'RGBA')
            width, height = img.size
            
            # フォント設定（システムフォントを使用）
            font_size = self.config['caption']['font_size']
            try:
                # 日本語フォントを試す
                font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", font_size)
            except:
                font = ImageFont.load_default()
                
            # テキストサイズ取得
            bbox = draw.textbbox((0, 0), text, font=font)
            text_width = bbox[2] - bbox[0]
            text_height = bbox[3] - bbox[1]
            
            # 背景矩形
            position = self.config['caption']['position']
            padding = 10
            
            if position == 'bottom':
                rect_y = height - text_height - padding * 2
            else:  # top
                rect_y = 0
                
            # 半透明背景
            bg_color = self._hex_to_rgba(
                self.config['caption']['background_color'],
                self.config['caption']['background_alpha']
            )
            draw.rectangle(
                [(0, rect_y), (width, rect_y + text_height + padding * 2)],
                fill=bg_color
            )
            
            # テキスト描画
            text_x = (width - text_width) // 2
            text_y = rect_y + padding
            text_color = self.config['caption']['text_color']
            draw.text((text_x, text_y), text, font=font, fill=text_color)
            
            return img
            
        except Exception as e:
            logger.error(f"テロップ追加エラー: {e}")
            return img
            
    def _hex_to_rgba(self, hex_color, alpha):
        """16進数カラーをRGBAに変換"""
        hex_color = hex_color.lstrip('#')
        r, g, b = tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))
        a = int(alpha * 255)
        return (r, g, b, a)
        
    def _display_no_image(self, frame_duration):
        """「No Image」画面を表示"""
        width, height = self._get_resolution()
        img = Image.new('RGB', (width, height), (0, 0, 0))
        draw = ImageDraw.Draw(img)
        
        text = "No Image"
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 48)
        except:
            font = ImageFont.load_default()
            
        bbox = draw.textbbox((0, 0), text, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]
        
        x = (width - text_width) // 2
        y = (height - text_height) // 2
        draw.text((x, y), text, font=font, fill=(255, 255, 255))
        
        self.current_image_name = "No Image"
        self.remaining_seconds = 0
        
        # 1秒分のフレームを送信
        fps = self.config['video']['fps']
        for _ in range(fps):
            if not self.running:
                break
            self._send_frame(img)
            time.sleep(frame_duration)
            
    def _send_frame(self, img):
        """フレームをGStreamerに送信"""
        try:
            # PIL画像をnumpy配列に変換
            frame_data = np.array(img)
            
            # 各appsrcに送信
            with self.lock:
                for appsrc in self.appsrc_list:
                    try:
                        # Gst.Bufferを作成
                        data = frame_data.tobytes()
                        buf = Gst.Buffer.new_wrapped(data)
                        
                        # フレーム送信
                        appsrc.emit('push-buffer', buf)
                    except Exception as e:
                        logger.error(f"フレーム送信エラー: {e}")
                        
        except Exception as e:
            logger.error(f"フレーム変換エラー: {e}")
            
    def get_status(self):
        """現在のステータスを取得"""
        return {
            'running': self.running,
            'current_image': self.current_image_name,
            'remaining_seconds': int(self.remaining_seconds),
            'total_images': len(self._get_active_images()),
            'current_index': self.current_index
        }
