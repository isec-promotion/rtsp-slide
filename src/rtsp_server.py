#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
RTSP Server Module
GStreamerを使用してスライドショーをRTSP配信
"""

import gi
gi.require_version('Gst', '1.0')
gi.require_version('GstRtspServer', '1.0')
from gi.repository import Gst, GstRtspServer, GLib
import threading
import logging
import time
from pathlib import Path

logger = logging.getLogger(__name__)


class RTSPSlideServer:
    """RTSPスライド配信サーバー"""
    
    def __init__(self, config, slide_manager_stream1, slide_manager_stream2):
        """
        初期化
        
        Args:
            config: 設定辞書
            slide_manager_stream1: ストリーム1用スライド管理オブジェクト
            slide_manager_stream2: ストリーム2用スライド管理オブジェクト
        """
        self.config = config
        self.slide_manager_stream1 = slide_manager_stream1
        self.slide_manager_stream2 = slide_manager_stream2
        self.server = None
        self.mainloop = None
        self.thread = None
        self.running = False
        
        # GStreamer初期化
        Gst.init(None)
        
    def start(self):
        """サーバー開始"""
        if self.running:
            logger.warning("RTSPサーバーは既に起動しています")
            return
            
        try:
            # RTSPサーバー作成
            self.server = GstRtspServer.RTSPServer()
            self.server.set_address(self.config['rtsp']['host'])
            self.server.set_service(str(self.config['rtsp']['port']))
            
            # マウントポイント設定
            mounts = self.server.get_mount_points()
            
            # Stream 1
            factory1 = self._create_factory(stream_id=1)
            mounts.add_factory(self.config['rtsp']['stream1_path'], factory1)
            logger.info(f"Stream 1 マウント: {self.config['rtsp']['stream1_path']}")
            
            # Stream 2
            factory2 = self._create_factory(stream_id=2)
            mounts.add_factory(self.config['rtsp']['stream2_path'], factory2)
            logger.info(f"Stream 2 マウント: {self.config['rtsp']['stream2_path']}")
            
            # サーバーアタッチ
            self.server.attach(None)
            
            # メインループをスレッドで実行
            self.mainloop = GLib.MainLoop()
            self.thread = threading.Thread(target=self._run_mainloop, daemon=True)
            self.running = True
            self.thread.start()
            
            logger.info(f"RTSPサーバー起動: rtsp://{self.config['rtsp']['host']}:{self.config['rtsp']['port']}")
            
        except Exception as e:
            logger.error(f"RTSPサーバー起動失敗: {e}")
            raise
            
    def _create_factory(self, stream_id):
        """
        RTSPメディアファクトリー作成
        
        Args:
            stream_id: ストリームID（1 or 2）
        """
        factory = GstRtspServer.RTSPMediaFactory()
        
        # 解像度設定
        width, height = self._get_resolution()
        fps = self.config['video']['fps']
        bitrate = self.config['video']['bitrate']
        
        # GStreamerパイプライン
        # appsrcで画像フレームを供給 → x264エンコード → RTSP配信
        launch_string = (
            f"( appsrc name=imagesrc is-live=true format=time "
            f"caps=video/x-raw,format=RGB,width={width},height={height},framerate={fps}/1 ! "
            f"videoconvert ! "
            f"x264enc tune=zerolatency bitrate={bitrate//1000} speed-preset=ultrafast ! "
            f"rtph264pay name=pay0 pt=96 )"
        )
        
        factory.set_launch(launch_string)
        factory.set_shared(True)
        
        # メディア設定時のコールバック（ストリームIDを渡す）
        factory.connect("media-configure", self._on_media_configure, stream_id)
        
        logger.debug(f"Factory作成 (Stream {stream_id}): {launch_string}")
        return factory
        
    def _get_resolution(self):
        """解像度を取得"""
        resolution = self.config['video']['resolution']
        if resolution == "720p":
            return (1280, 720)
        elif resolution == "1080p":
            return (1920, 1080)
        else:
            return (1920, 1080)  # デフォルト
            
    def _on_media_configure(self, factory, media, stream_id):
        """
        メディア設定時のコールバック
        
        Args:
            factory: RTSPMediaFactory
            media: RTSPMedia
            stream_id: ストリームID（1 or 2）
        """
        element = media.get_element()
        appsrc = element.get_by_name("imagesrc")
        
        if appsrc:
            # ストリームIDに応じたスライドマネージャーとappsrcを接続
            if stream_id == 1:
                self.slide_manager_stream1.connect_appsrc(appsrc)
                logger.debug("appsrcとスライドマネージャー（ストリーム1）を接続")
            else:
                self.slide_manager_stream2.connect_appsrc(appsrc)
                logger.debug("appsrcとスライドマネージャー（ストリーム2）を接続")
            
    def _run_mainloop(self):
        """メインループ実行"""
        try:
            logger.info("GLib MainLoop開始")
            self.mainloop.run()
        except Exception as e:
            logger.error(f"MainLoopエラー: {e}")
        finally:
            logger.info("GLib MainLoop終了")
            
    def stop(self):
        """サーバー停止"""
        if not self.running:
            logger.warning("RTSPサーバーは起動していません")
            return
            
        try:
            self.running = False
            
            if self.mainloop:
                self.mainloop.quit()
                
            if self.thread and self.thread.is_alive():
                self.thread.join(timeout=5)
                
            self.server = None
            self.mainloop = None
            self.thread = None
            
            logger.info("RTSPサーバー停止")
            
        except Exception as e:
            logger.error(f"RTSPサーバー停止エラー: {e}")
            
    def get_status(self):
        """サーバーステータス取得"""
        return {
            'running': self.running,
            'host': self.config['rtsp']['host'],
            'port': self.config['rtsp']['port'],
            'stream1_url': f"rtsp://{self.config['rtsp']['host']}:{self.config['rtsp']['port']}{self.config['rtsp']['stream1_path']}",
            'stream2_url': f"rtsp://{self.config['rtsp']['host']}:{self.config['rtsp']['port']}{self.config['rtsp']['stream2_path']}"
        }
