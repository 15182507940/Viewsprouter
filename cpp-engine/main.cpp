// Viewsprouter C++ 统计引擎
// 读 CSV（9 列含表头）→ 算五维指标 → 吐 JSON 到 stdout
// 只用 C++ 标准库，不引第三方
// 编译: g++ -O2 -std=c++17 main.cpp -o engine.exe
// 调用: engine.exe < demo_cocoon.csv

#include <cstdio>
#include <cstring>
#include <cmath>
#include <string>
#include <vector>
#include <map>
#include <algorithm>

using namespace std;

// 日期 → 连续天数（用于算采集时间跨度），采用 civil-from-days 反算
int daysFromCivil(int y, int m, int d) {
    y -= (m <= 2);
    int era = (y >= 0 ? y : y - 399) / 400;
    unsigned yoe = (unsigned)(y - era * 400);
    unsigned doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
    unsigned doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + (int)doe - 719468;
}

// "YYYY-MM-DD HH:MM:SS" → 当天第几秒（解析不出就返回 0）
int secOfDay(const string& ts) {
    if (ts.size() < 19) return 0;
    int h = atoi(ts.substr(11, 2).c_str());
    int mi = atoi(ts.substr(14, 2).c_str());
    int sec = atoi(ts.substr(17, 2).c_str());
    return h * 3600 + mi * 60 + sec;
}

// 完整时刻 → epoch 秒
long long epochSec(const string& ts) {
    int y = atoi(ts.substr(0, 4).c_str());
    int m = atoi(ts.substr(5, 2).c_str());
    int d = atoi(ts.substr(8, 2).c_str());
    return (long long)daysFromCivil(y, m, d) * 86400LL + secOfDay(ts);
}

// 设备码 → 名称（B站 history.dt）
const char* deviceName(int dt) {
    switch (dt) {
        case 1: case 3: case 5: case 7: return "手机";
        case 2: return "网页";
        case 4: case 6: return "平板";
        case 33: return "TV";
        default: return "";
    }
}

// 按逗号分割一行（本样例字段不含逗号与引号，简单分割即可）
vector<string> split(const string& line, char sep) {
    vector<string> out;
    string cur;
    for (char c : line) {
        if (c == sep) { out.push_back(cur); cur.clear(); }
        else if (c != '\r') cur.push_back(c);
    }
    out.push_back(cur);
    return out;
}

int main() {
    // 跳过可能的 UTF-8 BOM
    int c0 = getchar(), c1 = getchar(), c2 = getchar();
    if (!(c0 == 0xEF && c1 == 0xBB && c2 == 0xBF)) {
        ungetc(c2, stdin); ungetc(c1, stdin); ungetc(c0, stdin);
    }

    string all, line;
    char buf[4096];
    while (fgets(buf, sizeof(buf), stdin)) all += buf;

    // 按行切
    vector<string> rows;
    size_t pos = 0;
    while (pos < all.size()) {
        size_t nl = all.find('\n', pos);
        if (nl == string::npos) nl = all.size();
        rows.push_back(all.substr(pos, nl - pos));
        pos = nl + 1;
    }

    if (rows.empty()) {
        printf("{\"error\":\"empty input\"}\n");
        return 1;
    }

    // 表头校验
    vector<string> header = split(rows[0], ',');
    if (header.size() < 9) {
        printf("{\"error\":\"header fields < 9\"}\n");
        return 1;
    }

    // 列索引（按表头定位，稳健）
    int idx_category = -1, idx_watched_at = -1, idx_saved = -1, idx_finished = -1;
    for (int i = 0; i < (int)header.size(); i++) {
        if (header[i] == "category") idx_category = i;
        else if (header[i] == "watched_at") idx_watched_at = i;
        else if (header[i] == "saved") idx_saved = i;
        else if (header[i] == "finished") idx_finished = i;
    }
    if (idx_category < 0 || idx_watched_at < 0 || idx_saved < 0 || idx_finished < 0) {
        printf("{\"error\":\"missing required column\"}\n");
        return 1;
    }

    // 统计
    map<string, int> catCount;      // 品类 → 记录数
    map<string, int> authorCount;   // 作者 → 记录数
    int idx_title = -1, idx_author = -1, idx_duration = -1, idx_device = -1, idx_source = -1;
    for (int i = 0; i < (int)header.size(); i++) {
        if (header[i] == "title") idx_title = i;
        else if (header[i] == "author") idx_author = i;
        else if (header[i] == "duration_sec") idx_duration = i;
        else if (header[i] == "device") idx_device = i;
        else if (header[i] == "source") idx_source = i;
    }
    // 有 author 列（B站真实数据）就用它；没有则退回 title 的 '#' 前缀（样例数据）
    bool useAuthorCol = (idx_author >= 0);

    map<string, int> deviceCount;
    string firstDate, lastDate;
    string firstTs, lastTs;   // 首末记录的完整时刻，用来算真实覆盖时长

    // 原「看完率 / 收藏观看差」已删除：两者都依赖观看进度(progress)，
    // 而 B站/抖音的历史接口不保证给出可靠进度，算出来会失真（曾出现全 0%）。
    int total = 0, nightCount = 0, saveCount = 0, historyCount = 0;
    int idx_watched = -1;
    for (int i = 0; i < (int)header.size(); i++) if (header[i] == "watched_sec") idx_watched = i;
    (void)idx_watched;

    for (size_t i = 1; i < rows.size(); i++) {
        if (rows[i].empty()) continue;
        vector<string> f = split(rows[i], ',');
        if ((int)f.size() <= max(max(idx_category, idx_watched_at), max(idx_saved, idx_finished))) continue;

        total++;
        catCount[f[idx_category]]++;

        if (useAuthorCol && (int)f.size() > idx_author && !f[idx_author].empty()) {
            authorCount[f[idx_author]]++;
        } else if (idx_title >= 0 && (int)f.size() > idx_title) {
            string t = f[idx_title];
            size_t h = t.find('#');
            authorCount[(h == string::npos) ? t : t.substr(0, h)]++;
        }

        // 收藏夹条目只代表「兴趣」，不代表「看」：时段与收藏率只统计历史记录，
        // 否则收藏夹一次性倒进来会把深夜占比和收藏率一起带偏。
        bool isHistory = (idx_source < 0) || ((int)f.size() > idx_source && f[idx_source] != "fav");
        if (isHistory) historyCount++;

        // 时段：watched_at 形如 "2026-09-01 22:05:13"，取第 11-12 位为小时
        const string& wt = f[idx_watched_at];
        if (isHistory && wt.size() >= 13) {
            int hour = (wt[11] - '0') * 10 + (wt[12] - '0');
            if (hour >= 22 || hour <= 2) nightCount++;
        }
        if (wt.size() >= 10) {
            string d = wt.substr(0, 10);
            if (firstDate.empty() || d < firstDate) firstDate = d;
            if (d > lastDate) lastDate = d;
        }
        if (wt.size() >= 19) {
            if (firstTs.empty() || wt < firstTs) firstTs = wt;
            if (wt > lastTs) lastTs = wt;
        }
        if (idx_device >= 0 && (int)f.size() > idx_device) {
            string name = deviceName(atoi(f[idx_device].c_str()));
            if (!name.empty()) deviceCount[name]++;
        }
        if (isHistory && f[idx_saved] == "1") saveCount++;
    }

    if (total == 0) {
        printf("{\"error\":\"no records\"}\n");
        return 1;
    }

    // 1. 信息熵 = -Σ p·ln(p) / ln(品类数)
    double entropy = 0.0;
    for (auto& kv : catCount) {
        double p = (double)kv.second / total;
        if (p > 0) entropy -= p * log(p);
    }
    int catKinds = (int)catCount.size();
    if (catKinds > 1) entropy /= log((double)catKinds);

    // 2. 多样性 = 1 - Σ p²
    double simpson = 0.0;
    for (auto& kv : catCount) {
        double p = (double)kv.second / total;
        simpson += p * p;
    }
    double diversity = 1.0 - simpson;

    // 3. 重复率 = Top3 作者记录占比
    vector<pair<int, string>> authorSorted;
    for (auto& kv : authorCount) authorSorted.push_back({kv.second, kv.first});
    sort(authorSorted.begin(), authorSorted.end(), [](const pair<int,string>& a, const pair<int,string>& b){
        return a.first > b.first;
    });
    int top3 = 0;
    for (int i = 0; i < 3 && i < (int)authorSorted.size(); i++) top3 += authorSorted[i].first;
    double repeatRate = (double)top3 / total;

    // 4. 深夜占比（分母是历史记录数，不含收藏夹条目）
    double nightRatio = (historyCount > 0) ? (double)nightCount / historyCount : 0.0;

    // 5. 收藏率（收藏过的记录占比）
    //    原「看完率」已删除：B站/抖音的历史接口都不给可靠的观看进度，
    //    用 progress>=95% 判定看完会得出 0% 这种失真的结论，宁可不报。
    double saveRate = (historyCount > 0) ? (double)saveCount / historyCount : 0.0;
    if (saveRate > 1.0) saveRate = 1.0;

    // 输出 JSON
    printf("{");
    printf("\"entropy\":%.4f,", entropy);
    printf("\"diversity\":%.4f,", diversity);
    printf("\"repeat_rate\":%.4f,", repeatRate);
    printf("\"night_ratio\":%.4f,", nightRatio);
    printf("\"save_rate\":%.4f,", saveRate);
    printf("\"total\":%d,", total);
    printf("\"history_count\":%d,\"fav_count\":%d,", historyCount, total - historyCount);
    printf("\"author_count\":%d,", (int)authorCount.size());

    // 采集时间跨度（天）= 首末两条记录之间的**真实间隔**，向上取整，最少 1 天。
    // 以前是「首末日期相差 + 1」（数自然日）：选「近 1 天」只要跨过午夜就显示 2 天，
    // 和用户选的范围自相矛盾（选 7 天显示 8 天也是同一个毛病）。
    int daysSpan = 0;
    if (firstTs.size() >= 19 && lastTs.size() >= 19) {
        long long dur = epochSec(lastTs) - epochSec(firstTs);
        if (dur < 0) dur = 0;
        daysSpan = (int)((dur + 86399) / 86400);
        if (daysSpan < 1) daysSpan = 1;
    } else if (firstDate.size() == 10 && lastDate.size() == 10) {
        // 兜底：没有完整时刻时退回自然日计数
        int y1 = atoi(firstDate.substr(0, 4).c_str()), m1 = atoi(firstDate.substr(5, 2).c_str()), d1 = atoi(firstDate.substr(8, 2).c_str());
        int y2 = atoi(lastDate.substr(0, 4).c_str()), m2 = atoi(lastDate.substr(5, 2).c_str()), d2 = atoi(lastDate.substr(8, 2).c_str());
        daysSpan = daysFromCivil(y2, m2, d2) - daysFromCivil(y1, m1, d1) + 1;
    }
    printf("\"days_span\":%d,", daysSpan);
    printf("\"date_first\":\"%s\",\"date_last\":\"%s\",", firstDate.c_str(), lastDate.c_str());
    printf("\"device_dist\":{");
    bool dfirst = true;
    for (auto& kv : deviceCount) {
        if (!dfirst) printf(",");
        printf("\"%s\":%.4f", kv.first.c_str(), (double)kv.second / total);
        dfirst = false;
    }
    printf("},");
    printf("\"category_dist\":{");
    bool first = true;
    for (auto& kv : catCount) {
        if (!first) printf(",");
        printf("\"%s\":%.4f", kv.first.c_str(), (double)kv.second / total);
        first = false;
    }
    printf("}}\n");
    return 0;
}