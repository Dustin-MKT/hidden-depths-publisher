# Hidden Depths Publisher

Bộ đăng tự động cho trang Facebook **Hidden Depths**. Chạy trên GitHub Actions của bạn, dùng API chính thức của Meta.

```
Agent Claude (13:35 mỗi ngày)                 GitHub Actions (repo này)                      Facebook Page
 dựng video, QC ≥ 9/10  ──►  queue/HDxxx.json + Release HDxxx  ──►  publish.yml (30 phút/lần)  ──►  Reel hẹn giờ + Story + bình luận đầu
                                                                   insights.yml (06:23 mỗi ngày) ◄──  số liệu Reels
 đọc insights/summary.csv để chọn chủ đề tiếp theo  ◄────────────────────────────────────────────┘
```

## Thiết lập một lần (khoảng 20–30 phút)

### 1. Tạo app trên Meta for Developers
1. Vào https://developers.facebook.com/apps, bấm **Create app**, đăng nhập bằng tài khoản Facebook đang quản trị trang Hidden Depths.
2. Chọn use case liên quan tới **quản lý Trang** (Manage everything on your Page). Đặt tên app, ví dụ `Hidden Depths Publisher`.
3. Để app ở chế độ **Development** là đủ: bạn vừa là quản trị app vừa là quản trị trang, nên không cần gửi App Review.

### 2. Lấy Page access token không hết hạn
1. Mở **Graph API Explorer**: https://developers.facebook.com/tools/explorer
2. Ở ô *Meta App* chọn app vừa tạo. Ở *User or Page* chọn **Get User Access Token**.
3. Thêm các quyền: `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, `pages_manage_engagement`, `read_insights`. Bấm **Generate Access Token**, chọn trang **Hidden Depths** khi Facebook hỏi, đồng ý.
4. Kéo dài token: mở **Access Token Debugger** (https://developers.facebook.com/tools/debug/accesstoken), dán token vừa tạo, bấm **Debug**, rồi bấm **Extend Access Token** ở cuối trang. Sao chép token dài hạn mới.
5. Quay lại Graph API Explorer, dán token dài hạn vào ô Access Token, gọi `GET me/accounts`. Trong kết quả, tìm mục có `"name": "Hidden Depths"`, sao chép:
   - `id` → đây là **FB_PAGE_ID**
   - `access_token` → đây là **FB_PAGE_TOKEN** (token trang lấy từ token người dùng dài hạn sẽ không hết hạn)
6. Kiểm tra lại token trang trong Access Token Debugger: *Expires* phải là **Never**.

> Giữ token này như mật khẩu. Không dán vào chat, không gửi cho ai, kể cả Claude. Chỉ dán vào GitHub Secrets ở bước 3.
> Token sẽ mất hiệu lực nếu bạn đổi mật khẩu Facebook, rời quyền quản trị trang hoặc gỡ app; khi đó làm lại bước 2.

### 3. Lưu token vào GitHub
Trong repo này: **Settings → Secrets and variables → Actions → New repository secret**
- `FB_PAGE_ID` = id trang ở bước 2.5
- `FB_PAGE_TOKEN` = access_token trang ở bước 2.5

Tuỳ chọn (tab **Variables**): `MAX_REELS_PER_DAY` (mặc định 5), `MAX_POSTS_PER_DAY` (mặc định 3), `AI_DISCLOSURE` (mặc định `true`: gắn nhãn nội dung có dùng AI theo tham số `is_ai_generated` của Meta).

### 4. Kiểm tra kết nối
**Actions → check-connection → Run workflow**. Kết quả phải có dòng `READY`. Nếu báo thiếu quyền, làm lại bước 2.3 với đủ quyền.

## Cách hoạt động

- **Hàng đợi:** mỗi tập là một file `queue/HDxxx.json` (nhánh `main`) và thư mục `media/HDxxx/` trên nhánh mồ côi `media` chứa video (`HDxxx_<Slug>.mp4`), teaser Story (`HDxxx_story.mp4`), ảnh (`HPxxx_post.jpg`). Sau khi bài lên sóng, `prune_media.sh` dựng lại nhánh `media` chỉ giữ file chưa đăng. (GitHub Release vẫn được hỗ trợ dự phòng.)
- **publish.yml** chạy 30 phút/lần và mỗi khi có file mới trong `queue/`:
  - tập `queued` → tải video lên Meta, **hẹn giờ** đăng đúng `publish_at_vn` (giờ Việt Nam). Giờ quá gần (dưới 15 phút) sẽ được dời lên 20 phút sau.
  - tập `scheduled` đã tới giờ → xác nhận đã lên sóng, ghi link, đăng bình luận đầu (`first_comment`), đăng Story từ teaser.
  - Mọi bước được ghi lại vào file JSON nên chạy lại không bao giờ đăng trùng. Tập dừng giữa chừng ở trạng thái `uploading` sẽ không tự thử lại: kiểm tra Meta Business Suite trước rồi sửa trạng thái bằng tay.
  - Tối đa `MAX_PER_DAY` Reel trong 24 giờ (Meta cho tối đa 30).
- **insights.yml** chạy 06:23 mỗi sáng: lấy số liệu từng Reel (lượt phát, thời gian xem trung bình, người theo dõi mới, tương tác) vào `insights/`.
- Khi có lỗi, workflow báo **failed** và GitHub gửi email cho bạn.

## Loại bài

| `type` | Release cần có | Đăng qua |
|---|---|---|
| `reel` (mặc định) | `HDxxx_<Slug>.mp4`, tuỳ chọn `HDxxx_story.mp4` | `/{page}/video_reels` hẹn giờ + Story sau khi lên sóng |
| `photo` | `HDxxx_post.jpg` | `/{page}/photos` hẹn giờ |
| `text` | không cần | `/{page}/feed` hẹn giờ |

Giới hạn mỗi 24 giờ: `MAX_REELS_PER_DAY` (mặc định 5), `MAX_POSTS_PER_DAY` cho từng loại ảnh/chữ (mặc định 3).

## Định dạng `queue/HDxxx.json`

```json
{
  "id": "HD002",
  "topic": "Brine pools",
  "domain": "ocean",
  "title": "The lakes at the bottom of the sea",
  "publish_at_vn": "2026-12-09 07:30",
  "caption": "There are lakes at the bottom of the ocean...\n\n#HiddenDepths #ocean",
  "first_comment": "🧠 Fun fact: ...\n\n👇 Would you dare to dive here?",
  "story": true,
  "state": "queued"
}
```

## Dừng hoặc tạm ngưng
- Tạm dừng: **Actions → publish → … → Disable workflow**.
- Bỏ một tập chưa đăng: xoá file `queue/HDxxx.json` khi nó còn `queued`. Nếu đã `scheduled`, huỷ lịch trong Meta Business Suite.
