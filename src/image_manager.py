#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Image Manager Module
画像の管理、アップロード、サムネイル生成など
"""

import json
import hashlib
import logging
from pathlib import Path
from datetime import datetime
from PIL import Image, ImageOps
import shutil

logger = logging.getLogger(__name__)


class ImageManager:
    """画像管理クラス"""
    
    def __init__(self, config, images_json_path='data/images.json'):
        """
        初期化
        
        Args:
            config: 設定辞書
            images_json_path: 画像データベースのパス
        """
        self.config = config
        self.images_json_path = Path(images_json_path)
        self.upload_dir = Path(config['images']['upload_dir'])
        self.thumbnail_dir = Path(config['images']['thumbnail_dir'])
        
        # ディレクトリ作成
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.thumbnail_dir.mkdir(parents=True, exist_ok=True)
        
    def _load_data(self):
        """データベースを読み込み"""
        try:
            if self.images_json_path.exists():
                with open(self.images_json_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            else:
                return {"images": [], "version": 1, "last_updated": None, "backup": None}
        except Exception as e:
            logger.error(f"データ読み込みエラー: {e}")
            return {"images": [], "version": 1, "last_updated": None, "backup": None}
            
    def _save_data(self, data):
        """データベースを保存"""
        try:
            # バックアップ作成
            if self.images_json_path.exists():
                backup_path = self.images_json_path.with_suffix('.json.backup')
                shutil.copy2(self.images_json_path, backup_path)
                
            # 保存
            with open(self.images_json_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
                
            logger.info("画像データを保存しました")
            return True
        except Exception as e:
            logger.error(f"データ保存エラー: {e}")
            return False
            
    def get_images(self):
        """画像リストを取得"""
        data = self._load_data()
        return data.get('images', [])
        
    def get_image(self, image_id):
        """指定IDの画像情報を取得"""
        images = self.get_images()
        for img in images:
            if img['id'] == image_id:
                return img
        return None
        
    def add_image(self, file, filename=None):
        """
        画像を追加
        
        Args:
            file: アップロードファイルオブジェクト
            filename: ファイル名（省略時はfile.filenameを使用）
            
        Returns:
            dict: 追加された画像情報、またはNone
        """
        try:
            # ファイル名
            if filename is None:
                filename = file.filename
                
            # 拡張子チェック
            ext = Path(filename).suffix.lower().lstrip('.')
            if ext not in self.config['images']['allowed_extensions']:
                logger.error(f"非対応の拡張子: {ext}")
                return None
                
            # ファイルサイズチェック
            file.seek(0, 2)  # ファイル末尾へ
            size = file.tell()
            file.seek(0)  # 先頭に戻す
            
            if size > self.config['images']['max_file_size']:
                logger.error(f"ファイルサイズ超過: {size} > {self.config['images']['max_file_size']}")
                return None
                
            # 総容量チェック
            total_size = self._get_total_size()
            if total_size + size > self.config['images']['max_total_size']:
                logger.error(f"総容量超過: {total_size + size} > {self.config['images']['max_total_size']}")
                return None
                
            # 画像を開いて検証
            img = Image.open(file)
            img.verify()
            file.seek(0)  # 再度開くために先頭に戻す
            img = Image.open(file)
            
            # EXIF回転適用
            img = ImageOps.exif_transpose(img)
            
            # ユニークなファイル名生成
            unique_filename = self._generate_unique_filename(filename)
            image_path = self.upload_dir / unique_filename
            
            # 画像保存
            img.save(image_path, quality=95)
            
            # ハッシュ計算
            file_hash = self._calculate_hash(image_path)
            
            # サムネイル生成
            thumbnail_filename = self._generate_thumbnail(img, unique_filename)
            
            # データベースに追加
            data = self._load_data()
            images = data.get('images', [])
            
            # 新しいIDを生成
            max_id = max([img.get('id', 0) for img in images], default=0)
            new_id = max_id + 1
            
            # 新しい順序を設定（最後尾）
            max_order = max([img.get('order', 0) for img in images], default=-1)
            new_order = max_order + 1
            
            image_info = {
                'id': new_id,
                'filename': unique_filename,
                'original_filename': filename,
                'thumbnail': thumbnail_filename,
                'size': image_path.stat().st_size,
                'width': img.width,
                'height': img.height,
                'hash': file_hash,
                'caption': '',
                'duration': None,  # Noneの場合はデフォルト値を使用
                'fit_mode': None,  # Noneの場合はデフォルト値を使用
                'enabled': True,
                'order': new_order,
                'uploaded_at': datetime.now().isoformat()
            }
            
            images.append(image_info)
            data['images'] = images
            data['last_updated'] = datetime.now().isoformat()
            
            if self._save_data(data):
                logger.info(f"画像追加: {unique_filename}")
                return image_info
            else:
                # 保存失敗時はファイル削除
                image_path.unlink(missing_ok=True)
                (self.thumbnail_dir / thumbnail_filename).unlink(missing_ok=True)
                return None
                
        except Exception as e:
            logger.error(f"画像追加エラー: {e}", exc_info=True)
            return None
            
    def update_image(self, image_id, updates):
        """
        画像情報を更新
        
        Args:
            image_id: 画像ID
            updates: 更新内容の辞書
            
        Returns:
            bool: 成功したかどうか
        """
        try:
            data = self._load_data()
            images = data.get('images', [])
            
            for img in images:
                if img['id'] == image_id:
                    # 更新可能なフィールドのみ更新
                    allowed_fields = ['caption', 'duration', 'fit_mode', 'enabled', 'order']
                    for field in allowed_fields:
                        if field in updates:
                            img[field] = updates[field]
                            
                    data['last_updated'] = datetime.now().isoformat()
                    return self._save_data(data)
                    
            logger.warning(f"画像が見つかりません: ID={image_id}")
            return False
            
        except Exception as e:
            logger.error(f"画像更新エラー: {e}")
            return False
            
    def delete_image(self, image_id):
        """
        画像を削除
        
        Args:
            image_id: 画像ID
            
        Returns:
            bool: 成功したかどうか
        """
        try:
            data = self._load_data()
            images = data.get('images', [])
            
            # 対象画像を検索
            target = None
            for img in images:
                if img['id'] == image_id:
                    target = img
                    break
                    
            if target is None:
                logger.warning(f"画像が見つかりません: ID={image_id}")
                return False
                
            # ファイル削除
            image_path = self.upload_dir / target['filename']
            image_path.unlink(missing_ok=True)
            
            thumbnail_path = self.thumbnail_dir / target['thumbnail']
            thumbnail_path.unlink(missing_ok=True)
            
            # データベースから削除
            images.remove(target)
            data['images'] = images
            data['last_updated'] = datetime.now().isoformat()
            
            if self._save_data(data):
                logger.info(f"画像削除: {target['filename']}")
                return True
            return False
            
        except Exception as e:
            logger.error(f"画像削除エラー: {e}")
            return False
            
    def reorder_images(self, image_orders):
        """
        画像の順序を変更
        
        Args:
            image_orders: [{id: 1, order: 0}, {id: 2, order: 1}, ...]
            
        Returns:
            bool: 成功したかどうか
        """
        try:
            data = self._load_data()
            images = data.get('images', [])
            
            # 順序を更新
            order_map = {item['id']: item['order'] for item in image_orders}
            
            for img in images:
                if img['id'] in order_map:
                    img['order'] = order_map[img['id']]
                    
            data['last_updated'] = datetime.now().isoformat()
            return self._save_data(data)
            
        except Exception as e:
            logger.error(f"順序変更エラー: {e}")
            return False
            
    def _generate_unique_filename(self, original_filename):
        """ユニークなファイル名を生成"""
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        ext = Path(original_filename).suffix
        return f"{timestamp}{ext}"
        
    def _generate_thumbnail(self, img, filename):
        """サムネイル生成"""
        try:
            # サムネイルサイズ
            thumb_size = tuple(self.config['images']['thumbnail_size'])
            
            # サムネイル作成
            img_copy = img.copy()
            img_copy.thumbnail(thumb_size, Image.Resampling.LANCZOS)
            
            # 透過PNGの場合は白背景で合成
            if img_copy.mode == 'RGBA':
                background = Image.new('RGB', img_copy.size, (255, 255, 255))
                background.paste(img_copy, mask=img_copy.split()[3])
                img_copy = background
            elif img_copy.mode != 'RGB':
                img_copy = img_copy.convert('RGB')
                
            # 保存
            thumb_filename = f"thumb_{filename}"
            thumb_path = self.thumbnail_dir / thumb_filename
            img_copy.save(thumb_path, quality=85)
            
            logger.debug(f"サムネイル生成: {thumb_filename}")
            return thumb_filename
            
        except Exception as e:
            logger.error(f"サムネイル生成エラー: {e}")
            return None
            
    def _calculate_hash(self, file_path):
        """ファイルのハッシュを計算"""
        try:
            with open(file_path, 'rb') as f:
                return hashlib.sha256(f.read()).hexdigest()
        except Exception as e:
            logger.error(f"ハッシュ計算エラー: {e}")
            return None
            
    def _get_total_size(self):
        """総容量を取得"""
        total = 0
        for file_path in self.upload_dir.glob('*'):
            if file_path.is_file():
                total += file_path.stat().st_size
        return total
        
    def get_storage_info(self):
        """ストレージ情報を取得"""
        total_size = self._get_total_size()
        max_size = self.config['images']['max_total_size']
        
        return {
            'used': total_size,
            'max': max_size,
            'available': max_size - total_size,
            'percentage': (total_size / max_size * 100) if max_size > 0 else 0
        }
