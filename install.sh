#!/bin/bash
# RTSP Slide Show System - インストールスクリプト
# Raspberry Pi用

set -e

echo "=========================================="
echo "RTSP Slide Show System インストーラー"
echo "=========================================="
echo ""

# rootチェック
if [ "$EUID" -eq 0 ]; then
    echo "エラー: rootで実行しないでください"
    echo "使用方法: ./install.sh"
    exit 1
fi

# 現在のディレクトリ
INSTALL_DIR=$(pwd)
echo "インストールディレクトリ: $INSTALL_DIR"
echo ""

# システムパッケージのインストール
echo "1. システムパッケージをインストールしています..."
sudo apt-get update
sudo apt-get install -y \
    python3 \
    python3-pip \
    python3-gi \
    python3-gi-cairo \
    gir1.2-gst-rtsp-server-1.0 \
    gstreamer1.0-tools \
    gstreamer1.0-plugins-base \
    gstreamer1.0-plugins-good \
    gstreamer1.0-plugins-bad \
    gstreamer1.0-plugins-ugly \
    libgstreamer1.0-dev \
    libgstreamer-plugins-base1.0-dev \
    libx264-dev

echo "✓ システムパッケージのインストール完了"
echo ""

# Pythonパッケージのインストール
echo "2. Pythonパッケージをインストールしています..."
pip3 install -r requirements.txt --break-system-packages

echo "✓ Pythonパッケージのインストール完了"
echo ""

# ディレクトリ作成
echo "3. 必要なディレクトリを作成しています..."
mkdir -p data/images
mkdir -p data/thumbnails
mkdir -p logs
mkdir -p templates
mkdir -p static

echo "✓ ディレクトリ作成完了"
echo ""

# 実行権限付与
echo "4. 実行権限を設定しています..."
chmod +x main.py
chmod +x install.sh

echo "✓ 実行権限設定完了"
echo ""

# systemdサービス設定
echo "5. systemdサービスを設定しています..."

# サービスファイルのWorkingDirectoryを現在のディレクトリに変更
sed -i "s|WorkingDirectory=.*|WorkingDirectory=$INSTALL_DIR|" rtsp-slide.service
sed -i "s|ExecStart=.*|ExecStart=/usr/bin/python3 $INSTALL_DIR/main.py|" rtsp-slide.service
sed -i "s|User=.*|User=$USER|" rtsp-slide.service

# サービスファイルをコピー
sudo cp rtsp-slide.service /etc/systemd/system/

# systemdをリロード
sudo systemctl daemon-reload

echo "✓ systemdサービス設定完了"
echo ""

# 完了メッセージ
echo "=========================================="
echo "インストール完了！"
echo "=========================================="
echo ""
echo "次のコマンドでサービスを管理できます："
echo ""
echo "  起動:       sudo systemctl start rtsp-slide"
echo "  停止:       sudo systemctl stop rtsp-slide"
echo "  再起動:     sudo systemctl restart rtsp-slide"
echo "  状態確認:   sudo systemctl status rtsp-slide"
echo "  自動起動:   sudo systemctl enable rtsp-slide"
echo "  ログ確認:   sudo journalctl -u rtsp-slide -f"
echo ""
echo "手動で起動する場合："
echo "  python3 main.py"
echo ""
echo "Web UI アクセス："
echo "  http://$(hostname -I | awk '{print $1}'):8080"
echo ""
echo "RTSP ストリーム："
echo "  rtsp://$(hostname -I | awk '{print $1}'):8554/slide1"
echo "  rtsp://$(hostname -I | awk '{print $1}'):8554/slide2"
echo ""
