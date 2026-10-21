// MiniWorkBuddy C++ 统计引擎
// 读 CSV（9 列含表头）→ 算六维指标 → 吐 JSON 到 stdout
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
    int idx_title = -1, idx_author = -1, idx_duration = -1;
    for (int i = 0; i < (int)header.size(); i++) {
        if (header[i] == "title") idx_title = i;
        else if (header[i] == "author") idx_author = i;
        else if (header[i] == "duration_sec") idx_duration = i;
    }
    // 有 author 列（B站真实数据）就用它；没有则退回 title 的 '#' 前缀（样例数据）
    bool useAuthorCol = (idx_author >= 0);

    // durationKnown：时长>0 的记录数，作为完播率的分母。
    // 拿不到时长的记录（直播/专栏/字段缺失）不能算「没看完」，否则完播率会被系统性低估。
    int total = 0, nightCount = 0, finishCount = 0, saveCount = 0, durationKnown = 0;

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

        // 时段：watched_at 形如 "2026-09-01 22:05:13"，取第 11-12 位为小时
        const string& wt = f[idx_watched_at];
        if (wt.size() >= 13) {
            int hour = (wt[11] - '0') * 10 + (wt[12] - '0');
            if (hour >= 22 || hour <= 2) nightCount++;
        }
        if (f[idx_finished] == "1") finishCount++;
        if (f[idx_saved] == "1") saveCount++;
        if (idx_duration >= 0 && (int)f.size() > idx_duration) {
            int d = atoi(f[idx_duration].c_str());
            if (d > 0) durationKnown++;
        }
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

    // 4. 深夜占比
    double nightRatio = (double)nightCount / total;

    // 5. 看完率 = 已看完数 / 已知时长的记录数
    //    分母用 durationKnown 而不是 total：拿不到时长的记录不能算「没看完」
    double finishRate = (durationKnown > 0) ? (double)finishCount / durationKnown : 0.0;

    // 6. 收藏-观看差 = max(0, 收藏率 - 看完率)，反映假收藏程度
    double saveRate = (double)saveCount / total;
    double saveWatchGap = saveRate - finishRate;
    if (saveWatchGap < 0) saveWatchGap = 0;

    // 输出 JSON
    printf("{");
    printf("\"entropy\":%.4f,", entropy);
    printf("\"diversity\":%.4f,", diversity);
    printf("\"repeat_rate\":%.4f,", repeatRate);
    printf("\"night_ratio\":%.4f,", nightRatio);
    printf("\"finish_rate\":%.4f,", finishRate);
    printf("\"save_watch_gap\":%.4f,", saveWatchGap);
    printf("\"total\":%d,", total);
    printf("\"duration_known\":%d,", durationKnown);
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