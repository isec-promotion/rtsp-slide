#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
RTSP Slide Show System - Main Entry Point
Raspberry Pi用RTSPスライドショー配信システム
"""

import sys
import signal
import logging
import yaml
from pathlib import Path
import threading

# srcディレクトリをパスに追加
sys.path.insert(0, str(Path(__file__).parent / 'src'))

from rtsp_server import RTSPSlideServer
from slide_manager import SlideManager
from image_manager import ImageManager
from web_app import WebApp


def setup_logging(config):
    """ロギング設定"""
    log_dir = Path(config['logging']['file']).parent
    log_dir.mkdir(parents=True, exist_ok=True)
    
    logging.basicConfig(
        level=getattr(logging, config['logging']['level']),
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(config['logging']['file'], encoding='utf-8'),
            logging.StreamHandler()
        ]
    )


def load_config(config_path='config.yaml'):
    """設定ファイル読み込み"""
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
        return config
    except Exception as e:
        print(f"設定ファイル読み込みエラー: {e}")
        sys.exit(1)


class RTSPSlideSystem:
    """RTSPスライドショーシステム"""
    
    def __init__(self, config):
        """初期化"""
        self.config = config
        self.logger = logging.getLogger(__name__)
        
        # 各コンポーネント初期化
        self.logger.info("システム初期化開始")
        
        # 画像マネージャー（ストリーム1用）
        self.image_manager_stream1 = ImageManager(config, images_json_path='data/images_stream1.json')
        self.logger.info("画像マネージャー（ストリーム1）初期化完了")
        
        # 画像マネージャー（ストリーム2用）
        # ストリーム2用のディレクトリを設定
        config_stream2 = config.copy()
        config_stream2['images'] = config['images'].copy()
        config_stream2['images']['upload_dir'] = 'data/images_stream2'
        config_stream2['images']['thumbnail_dir'] = 'data/thumbnails_stream2'
        self.image_manager_stream2 = ImageManager(config_stream2, images_json_path='data/images_stream2.json')
        self.logger.info("画像マネージャー（ストリーム2）初期化完了")
        
        # スライドマネージャー（ストリーム1用）
        self.slide_manager_stream1 = SlideManager(config, images_json_path='data/images_stream1.json')
        self.logger.info("スライドマネージャー（ストリーム1）初期化完了")
        
        # スライドマネージャー（ストリーム2用）
        self.slide_manager_stream2 = SlideManager(config_stream2, images_json_path='data/images_stream2.json')
        self.logger.info("スライドマネージャー（ストリーム2）初期化完了")
        
        # RTSPサーバー
        self.rtsp_server = RTSPSlideServer(config, self.slide_manager_stream1, self.slide_manager_stream2)
        self.logger.info("RTSPサーバー初期化完了")
        
        # Webアプリ
        self.web_app = WebApp(config, self.image_manager_stream1, self.image_manager_stream2, 
                             self.slide_manager_stream1, self.slide_manager_stream2, self.rtsp_server)
        self.logger.info("Webアプリ初期化完了")
        
        # シグナルハンドラ設定
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
        
    def start(self):
        """システム起動"""
        try:
            self.logger.info("=" * 60)
            self.logger.info("RTSP スライドショーシステム起動")
            self.logger.info("=" * 60)
            
            # スライドマネージャー開始
            self.slide_manager_stream1.start()
            self.slide_manager_stream2.start()
            
            # RTSPサーバー開始
            self.rtsp_server.start()
            
            # RTSP URL表示
            status = self.rtsp_server.get_status()
            self.logger.info(f"Stream 1: {status['stream1_url']}")
            self.logger.info(f"Stream 2: {status['stream2_url']}")
            
            # Web UI URL表示
            self.logger.info(f"Web UI: http://{self.config['web']['host']}:{self.config['web']['port']}")
            self.logger.info("=" * 60)
            
            # Webアプリ起動（ブロッキング）
            self.web_app.run()
            
        except Exception as e:
            self.logger.error(f"システム起動エラー: {e}", exc_info=True)
            self.stop()
            sys.exit(1)
            
    def stop(self):
        """システム停止"""
        try:
            self.logger.info("システム停止処理開始")
            
            # RTSPサーバー停止
            if hasattr(self, 'rtsp_server'):
                self.rtsp_server.stop()
                
            # スライドマネージャー停止
            if hasattr(self, 'slide_manager_stream1'):
                self.slide_manager_stream1.stop()
            if hasattr(self, 'slide_manager_stream2'):
                self.slide_manager_stream2.stop()
                
            self.logger.info("システム停止完了")
            
        except Exception as e:
            self.logger.error(f"停止処理エラー: {e}")
            
    def _signal_handler(self, signum, frame):
        """シグナルハンドラ"""
        self.logger.info(f"シグナル受信: {signum}")
        self.stop()
        sys.exit(0)


def main():
    """メイン関数"""
    print("RTSP Slide Show System for Raspberry Pi")
    print("=" * 60)
    
    # 設定ファイル読み込み
    config = load_config()
    
    # ロギング設定
    setup_logging(config)
    
    logger = logging.getLogger(__name__)
    logger.info("設定ファイル読み込み完了")
    
    # システム作成と起動
    system = RTSPSlideSystem(config)
    system.start()


if __name__ == '__main__':
    main()
