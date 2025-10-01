#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Web Application Module
Flask ベースの管理UI
"""

from flask import Flask, render_template, request, jsonify, send_from_directory
from werkzeug.security import check_password_hash, generate_password_hash
from functools import wraps
import logging
import yaml
from pathlib import Path

logger = logging.getLogger(__name__)


class WebApp:
    """Web管理アプリケーション"""
    
    def __init__(self, config, image_manager_stream1, image_manager_stream2, slide_manager_stream1, slide_manager_stream2, rtsp_server):
        """
        初期化
        
        Args:
            config: 設定辞書
            image_manager_stream1: Stream1用ImageManagerインスタンス
            image_manager_stream2: Stream2用ImageManagerインスタンス
            slide_manager_stream1: Stream1用SlideManagerインスタンス
            slide_manager_stream2: Stream2用SlideManagerインスタンス
            rtsp_server: RTSPSlideServerインスタンス
        """
        self.config = config
        self.image_manager_stream1 = image_manager_stream1
        self.image_manager_stream2 = image_manager_stream2
        self.slide_manager_stream1 = slide_manager_stream1
        self.slide_manager_stream2 = slide_manager_stream2
        self.rtsp_server = rtsp_server
        
        # Flaskアプリ作成
        self.app = Flask(__name__, 
                        template_folder='../templates',
                        static_folder='../static')
        self.app.config['MAX_CONTENT_LENGTH'] = config['images']['max_file_size']
        self.app.secret_key = 'rtsp-slide-secret-key-change-this'
        
        # ルート設定
        self._setup_routes()
        
    def _setup_routes(self):
        """ルート設定"""
        
        # Basic認証デコレータ
        def requires_auth(f):
            @wraps(f)
            def decorated(*args, **kwargs):
                if not self.config['web']['auth_enabled']:
                    return f(*args, **kwargs)
                    
                auth = request.authorization
                if not auth or not self._check_auth(auth.username, auth.password):
                    return ('認証が必要です', 401, {
                        'WWW-Authenticate': 'Basic realm="Login Required"'
                    })
                return f(*args, **kwargs)
            return decorated
            
        # トップページ
        @self.app.route('/')
        @requires_auth
        def index():
            return render_template('index.html')
            
        # 画像一覧取得
        @self.app.route('/api/images', methods=['GET'])
        @requires_auth
        def get_images():
            try:
                stream = request.args.get('stream', 'stream1')
                image_manager = self.image_manager_stream1 if stream == 'stream1' else self.image_manager_stream2
                
                images = image_manager.get_images()
                storage = image_manager.get_storage_info()
                return jsonify({
                    'success': True,
                    'images': images,
                    'storage': storage
                })
            except Exception as e:
                logger.error(f"画像一覧取得エラー: {e}")
                return jsonify({'success': False, 'error': str(e)}), 500
                
        # 画像アップロード
        @self.app.route('/api/images', methods=['POST'])
        @requires_auth
        def upload_image():
            try:
                stream = request.args.get('stream', 'stream1')
                image_manager = self.image_manager_stream1 if stream == 'stream1' else self.image_manager_stream2
                
                if 'file' not in request.files:
                    return jsonify({'success': False, 'error': 'ファイルが指定されていません'}), 400
                    
                file = request.files['file']
                if file.filename == '':
                    return jsonify({'success': False, 'error': 'ファイルが選択されていません'}), 400
                    
                result = image_manager.add_image(file)
                if result:
                    # スライドマネージャーに再読み込みを通知
                    if stream == 'stream1':
                        self.slide_manager_stream1.reload_images()
                    else:
                        self.slide_manager_stream2.reload_images()
                    return jsonify({'success': True, 'image': result})
                else:
                    return jsonify({'success': False, 'error': '画像の追加に失敗しました'}), 500
                    
            except Exception as e:
                logger.error(f"画像アップロードエラー: {e}")
                return jsonify({'success': False, 'error': str(e)}), 500
                
        # 画像更新
        @self.app.route('/api/images/<int:image_id>', methods=['PUT'])
        @requires_auth
        def update_image(image_id):
            try:
                stream = request.args.get('stream', 'stream1')
                image_manager = self.image_manager_stream1 if stream == 'stream1' else self.image_manager_stream2
                
                data = request.get_json()
                if not data:
                    return jsonify({'success': False, 'error': '更新データがありません'}), 400
                    
                result = image_manager.update_image(image_id, data)
                if result:
                    # スライドマネージャーに再読み込みを通知
                    if stream == 'stream1':
                        self.slide_manager_stream1.reload_images()
                    else:
                        self.slide_manager_stream2.reload_images()
                    return jsonify({'success': True})
                else:
                    return jsonify({'success': False, 'error': '画像の更新に失敗しました'}), 500
                    
            except Exception as e:
                logger.error(f"画像更新エラー: {e}")
                return jsonify({'success': False, 'error': str(e)}), 500
                
        # 画像削除
        @self.app.route('/api/images/<int:image_id>', methods=['DELETE'])
        @requires_auth
        def delete_image(image_id):
            try:
                stream = request.args.get('stream', 'stream1')
                image_manager = self.image_manager_stream1 if stream == 'stream1' else self.image_manager_stream2
                
                result = image_manager.delete_image(image_id)
                if result:
                    # スライドマネージャーに再読み込みを通知
                    if stream == 'stream1':
                        self.slide_manager_stream1.reload_images()
                    else:
                        self.slide_manager_stream2.reload_images()
                    return jsonify({'success': True})
                else:
                    return jsonify({'success': False, 'error': '画像の削除に失敗しました'}), 500
                    
            except Exception as e:
                logger.error(f"画像削除エラー: {e}")
                return jsonify({'success': False, 'error': str(e)}), 500
                
        # 画像順序変更
        @self.app.route('/api/images/order', methods=['PUT'])
        @requires_auth
        def reorder_images():
            try:
                stream = request.args.get('stream', 'stream1')
                image_manager = self.image_manager_stream1 if stream == 'stream1' else self.image_manager_stream2
                
                data = request.get_json()
                if not data or 'orders' not in data:
                    return jsonify({'success': False, 'error': '順序データがありません'}), 400
                    
                result = image_manager.reorder_images(data['orders'])
                if result:
                    # スライドマネージャーに再読み込みを通知
                    if stream == 'stream1':
                        self.slide_manager_stream1.reload_images()
                    else:
                        self.slide_manager_stream2.reload_images()
                    return jsonify({'success': True})
                else:
                    return jsonify({'success': False, 'error': '順序変更に失敗しました'}), 500
                    
            except Exception as e:
                logger.error(f"順序変更エラー: {e}")
                return jsonify({'success': False, 'error': str(e)}), 500
                
        # ステータス取得
        @self.app.route('/api/status', methods=['GET'])
        @requires_auth
        def get_status():
            try:
                rtsp_status = self.rtsp_server.get_status()
                slide_status_stream1 = self.slide_manager_stream1.get_status()
                slide_status_stream2 = self.slide_manager_stream2.get_status()
                
                # 両方のストリームが動いているかチェック
                slide_running = slide_status_stream1['running'] or slide_status_stream2['running']
                
                return jsonify({
                    'success': True,
                    'rtsp': rtsp_status,
                    'slide': {
                        'running': slide_running,
                        'current_image': slide_status_stream1['current_image'],
                        'remaining_seconds': slide_status_stream1['remaining_seconds']
                    }
                })
            except Exception as e:
                logger.error(f"ステータス取得エラー: {e}")
                return jsonify({'success': False, 'error': str(e)}), 500
                
        # 設定取得
        @self.app.route('/api/config', methods=['GET'])
        @requires_auth
        def get_config():
            try:
                # パスワードなどの機密情報は除外
                safe_config = self.config.copy()
                if 'web' in safe_config and 'auth_password' in safe_config['web']:
                    safe_config['web']['auth_password'] = '****'
                    
                return jsonify({
                    'success': True,
                    'config': safe_config
                })
            except Exception as e:
                logger.error(f"設定取得エラー: {e}")
                return jsonify({'success': False, 'error': str(e)}), 500
                
        # 設定更新
        @self.app.route('/api/config', methods=['PUT'])
        @requires_auth
        def update_config():
            try:
                data = request.get_json()
                if not data:
                    return jsonify({'success': False, 'error': '設定データがありません'}), 400
                    
                # 設定ファイルを更新
                config_path = Path('config.yaml')
                with open(config_path, 'w', encoding='utf-8') as f:
                    yaml.dump(data, f, allow_unicode=True, default_flow_style=False)
                    
                # メモリ上の設定も更新
                self.config.update(data)
                
                # 変更を適用するには再起動が必要
                return jsonify({
                    'success': True,
                    'message': '設定を保存しました。変更を適用するにはサービスを再起動してください。'
                })
            except Exception as e:
                logger.error(f"設定更新エラー: {e}")
                return jsonify({'success': False, 'error': str(e)}), 500
                
        # サムネイル画像配信
        @self.app.route('/thumbnails/<path:filename>')
        @requires_auth
        def serve_thumbnail(filename):
            stream = request.args.get('stream', 'stream1')
            
            if stream == 'stream1':
                thumbnail_dir = Path(self.config['images']['thumbnail_dir'])
            else:
                thumbnail_dir = Path(self.config['images']['thumbnail_dir']).parent / 'thumbnails_stream2'
            
            # 相対パスの場合は絶対パスに変換
            if not thumbnail_dir.is_absolute():
                thumbnail_dir = Path(__file__).parent.parent / thumbnail_dir
            return send_from_directory(thumbnail_dir.resolve(), filename)
            
        # 画像配信（プレビュー用）
        @self.app.route('/images/<path:filename>')
        @requires_auth
        def serve_image(filename):
            stream = request.args.get('stream', 'stream1')
            
            if stream == 'stream1':
                upload_dir = Path(self.config['images']['upload_dir'])
            else:
                upload_dir = Path(self.config['images']['upload_dir']).parent / 'images_stream2'
            
            # 相対パスの場合は絶対パスに変換
            if not upload_dir.is_absolute():
                upload_dir = Path(__file__).parent.parent / upload_dir
            return send_from_directory(upload_dir.resolve(), filename)
            
    def _check_auth(self, username, password):
        """認証チェック"""
        return (username == self.config['web']['auth_username'] and
                password == self.config['web']['auth_password'])
                
    def run(self):
        """Webサーバー起動"""
        host = self.config['web']['host']
        port = self.config['web']['port']
        
        logger.info(f"Web UI起動: http://{host}:{port}")
        
        # 本番環境では別のWSGIサーバー（gunicorn等）を使用することを推奨
        self.app.run(
            host=host,
            port=port,
            debug=False,
            threaded=True
        )
