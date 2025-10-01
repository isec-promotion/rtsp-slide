# RTSP スライドショーシステム for Raspberry Pi

Raspberry Pi で動作する、静止画を RTSP ストリームとして配信するシステムです。監視カメラシステムの空きチャンネルに説明画像やスライドショーを表示できます。

## 主な機能

- 📺 **RTSP 配信**: 静止画を動画化して RTSP（H.264）で配信
- 🎬 **スライドショー**: 複数画像を自動切替（5〜600 秒/枚）
- 🖼️ **画像管理**: ブラウザ UI で簡単に画像アップロード・管理
- 📝 **テロップ表示**: 画像に説明文を重畳表示
- 🔄 **自動起動**: systemd による自動起動・障害時再起動
- 💾 **簡単操作**: ドラッグ&ドロップで画像アップロード、並び替え

## システム要件

- **ハードウェア**: Raspberry Pi 3/4/5（推奨: 4 以上）
- **OS**: Raspberry Pi OS（最新版）
- **Python**: 3.7 以上
- **ネットワーク**: 有線/無線 LAN

## インストール

### 1. リポジトリのクローンまたはファイルのコピー

```bash
cd ~
# このディレクトリ全体をRaspberry Piにコピー
```

### 2. インストールスクリプトの実行

```bash
cd rtsp-slide
chmod +x install.sh
./install.sh
```

インストールスクリプトは以下を自動的に実行します：

- 必要なシステムパッケージのインストール
- Python ライブラリのインストール（--break-system-packages 使用）
- ディレクトリの作成
- systemd サービスの登録

**注意**: Debian 12 (bookworm) 以降では、システムの Python 環境保護のため `--break-system-packages` オプションを使用します。

### 3. サービスの起動

```bash
# サービスを起動
sudo systemctl start rtsp-slide

# 起動時に自動起動する設定
sudo systemctl enable rtsp-slide

# ステータス確認
sudo systemctl status rtsp-slide
```

## 使い方

### Web 管理画面へのアクセス

ブラウザで以下の URL にアクセス：

```
http://<Raspberry PiのIPアドレス>:8080
```

### 画像のアップロード

1. Web 管理画面の「画像アップロード」セクションにファイルをドラッグ&ドロップ
2. または、クリックしてファイル選択ダイアログから選択
3. 対応形式: JPEG, PNG（最大 10MB/枚）

### スライドショーの設定

1. アップロードした画像に説明文を入力
2. 配信対象のチェックボックスで表示/非表示を切替
3. ドラッグ&ドロップで表示順序を変更
4. 「変更を保存」ボタンをクリックで反映

### RTSP ストリームの視聴

受信側の機器（監視カメラシステムなど）で以下の URL を設定：

```
rtsp://<Raspberry PiのIPアドレス>:8554/slide1
rtsp://<Raspberry PiのIPアドレス>:8554/slide2
```

VLC などのプレーヤーでもテスト視聴できます：

```bash
vlc rtsp://192.168.1.100:8554/slide1
```

## 設定ファイル

`config.yaml` で詳細設定が可能です：

### 主な設定項目

```yaml
# 映像設定
video:
  resolution: "1080p" # 720p または 1080p
  fps: 10 # 5, 10, または 15
  bitrate: 2000000 # ビットレート

# スライドショー設定
slideshow:
  default_duration: 10 # デフォルト表示時間（秒）
  default_fit_mode: "fit" # fit, fill, center

# テロップ設定
caption:
  enabled: true
  font_size: 24
  position: "bottom" # bottom または top

# 管理UI設定
web:
  host: "0.0.0.0"
  port: 8080
  auth_enabled: false # Basic認証の有効化
```

## サービス管理コマンド

```bash
# 起動
sudo systemctl start rtsp-slide

# 停止
sudo systemctl stop rtsp-slide

# 再起動
sudo systemctl restart rtsp-slide

# 状態確認
sudo systemctl status rtsp-slide

# ログ確認
sudo journalctl -u rtsp-slide -f

# 自動起動を有効化
sudo systemctl enable rtsp-slide

# 自動起動を無効化
sudo systemctl disable rtsp-slide
```

## 手動起動（開発・テスト用）

```bash
cd ~/rtsp-slide
python3 main.py
```

Ctrl+C で停止します。

## トラブルシューティング

### サービスが起動しない

```bash
# ログを確認
sudo journalctl -u rtsp-slide -n 50

# 手動起動でエラー確認
python3 main.py
```

### GStreamer のエラー

```bash
# GStreamerパッケージの再インストール
sudo apt-get install --reinstall \
    gir1.2-gst-rtsp-server-1.0 \
    gstreamer1.0-plugins-bad \
    gstreamer1.0-plugins-ugly \
    libx264-dev
```

### 画像が表示されない

1. `data/images.json` のバックアップから復元
2. ログファイル `logs/rtsp-slide.log` を確認
3. ブラウザのコンソールで JavaScript エラーを確認

### 同一ネットワークから Web UI にアクセスできない

Raspberry Pi のファイアウォールがポートをブロックしている可能性があります：

```bash
# ファイアウォール状態を確認
sudo ufw status

# ファイアウォールが有効な場合、ポートを開放
sudo ufw allow 8080/tcp
sudo ufw allow 8554/tcp

# または、iptablesを使用している場合
sudo iptables -A INPUT -p tcp --dport 8080 -j ACCEPT
sudo iptables -A INPUT -p tcp --dport 8554 -j ACCEPT
sudo iptables-save | sudo tee /etc/iptables/rules.v4

# ポートが開いているか確認
sudo netstat -tulpn | grep -E '8080|8554'
```

**確認手順**:

1. Raspberry Pi で実行: `ip addr` または `hostname -I` で IP アドレスを確認
2. 同じネットワークの PC で: `http://192.168.x.x:8080` にアクセス
3. ping テスト: `ping 192.168.x.x`

### ストリームに接続できない

1. ファイアウォール設定を確認（上記参照）
2. Raspberry Pi の IP アドレスが正しいか確認
3. ネットワーク接続を確認

```bash
# RTSPポートの確認
sudo netstat -tulpn | grep 8554
```

## ディレクトリ構造

```
rtsp-slide/
├── main.py                 # メインスクリプト
├── config.yaml            # 設定ファイル
├── requirements.txt       # Python依存パッケージ
├── install.sh            # インストールスクリプト
├── rtsp-slide.service    # systemdサービス定義
├── README.md             # このファイル
├── spec.md               # 要件定義書
├── src/                  # ソースコード
│   ├── rtsp_server.py    # RTSP配信
│   ├── slide_manager.py  # スライド管理
│   ├── image_manager.py  # 画像管理
│   └── web_app.py        # Web UI
├── templates/            # HTMLテンプレート
│   └── index.html
├── data/                 # データ保存
│   ├── images/          # アップロード画像
│   ├── thumbnails/      # サムネイル
│   └── images.json      # 画像データベース
└── logs/                # ログファイル
    └── rtsp-slide.log
```

## セキュリティ

- デフォルトでは Basic 認証は無効です
- LAN 内での使用を想定しています
- インターネットに公開する場合は認証を有効化してください

### Basic 認証の設定

`config.yaml` を編集：

```yaml
web:
  auth_enabled: true
  auth_username: "admin"
  auth_password: "your-password"
```

設定後、サービスを再起動してください。

## パフォーマンス

- **推奨解像度**: 1080p @ 10fps（Raspberry Pi 4）
- **720p**: より軽量、低スペックでも動作
- **メモリ使用量**: 約 200〜300MB
- **CPU 使用率**: 5〜15%（エンコード時）

## 既知の制限事項

- 同時配信数: 2 ストリーム
- 最大画像数: 制限なし（容量 1GB まで）
- 対応形式: JPEG, PNG
- アニメーション GIF: 非対応

## ライセンス

このプロジェクトは自由に使用・改変できます。

## サポート

問題が発生した場合：

1. ログファイルを確認: `logs/rtsp-slide.log`
2. systemd ログを確認: `sudo journalctl -u rtsp-slide`
3. 設定ファイルを確認: `config.yaml`

## 更新履歴

### Version 1.0 (2025/10/01)

- 初版リリース
- RTSP 配信機能
- Web UI 実装
- スライドショー機能
- テロップ表示機能

## 貢献

バグ報告や機能要望は歓迎します。

---

© 2025 RTSP Slide Show System
