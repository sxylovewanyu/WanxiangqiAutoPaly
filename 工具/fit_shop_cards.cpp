// fit_shop_cards.cpp — 商店卡牌主卡图模板拟合（SIFT+FLANN，多线程）
// 用法: ./fit_shop_cards <拟合用/商店拟合用> <裁片目录> <输出.csv> [threads]
#include <opencv2/opencv.hpp>
#include <opencv2/features2d.hpp>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <mutex>
#include <queue>
#include <thread>
#include <unordered_map>
#include <vector>

namespace fs = std::filesystem;

struct Entry { std::string cat, name; };

static std::queue<std::string> g_tasks;
static std::mutex g_mtx;
static std::vector<Entry> g_entries;
static cv::Mat g_trainDesc, g_labels;
static std::vector<std::pair<std::string, std::array<int,3>>> g_results;
static std::mutex g_resMtx;

static std::string parseName(const std::string& s) {
    auto b = s.rfind('_');
    std::string core = (b == std::string::npos) ? s : s.substr(0, b);
    auto c = core.find('_');
    return (c == std::string::npos) ? core : core.substr(c + 1);
}

static void worker(int tid) {
    cv::Ptr<cv::SIFT> sift = cv::SIFT::create(400);
    cv::Ptr<cv::FlannBasedMatcher> matcher = cv::FlannBasedMatcher::create();
    std::vector<cv::Mat> trains = { g_trainDesc };
    matcher->add(trains);
    matcher->train();
    while (true) {
        std::string path;
        {
            std::lock_guard<std::mutex> lk(g_mtx);
            if (g_tasks.empty()) return;
            path = g_tasks.front(); g_tasks.pop();
        }
        cv::Mat img = cv::imread(path, cv::IMREAD_GRAYSCALE);
        int topIdx = -1, topVotes = 0, secondVotes = 0;
        if (!img.empty()) {
            int y0 = int(img.rows * 0.03), y1 = int(img.rows * 0.58);
            cv::Mat art = img(cv::Range(y0, y1), cv::Range::all());
            std::vector<cv::KeyPoint> kp;
            cv::Mat desc;
            sift->detectAndCompute(art, cv::noArray(), kp, desc);
            if (desc.rows >= 6) {
                std::vector<std::vector<cv::DMatch>> knn;
                matcher->knnMatch(desc, knn, 2);
                std::unordered_map<int,int> votes;
                for (auto& pr : knn) {
                    if (pr.size() < 2) continue;
                    if (pr[0].distance < 0.72f * pr[1].distance) {
                        int i = g_labels.at<int>(pr[0].trainIdx);
                        votes[i]++;
                    }
                }
                for (auto& kv : votes) {
                    if (kv.second > topVotes) { secondVotes = topVotes; topVotes = kv.second; topIdx = kv.first; }
                    else if (kv.second > secondVotes) secondVotes = kv.second;
                }
            }
        }
        std::lock_guard<std::mutex> lk(g_resMtx);
        g_results.push_back({ path, { topIdx, topVotes, secondVotes } });
    }
}

int main(int argc, char** argv) {
    if (argc < 4) { std::cerr << "usage: fit_shop_cards <standards> <crops> <out.csv> [threads]\n"; return 1; }
    std::string stdDir = argv[1], cropDir = argv[2], outCsv = argv[3];
    int nThreads = argc > 4 ? std::atoi(argv[4]) : (int)std::thread::hardware_concurrency();

    cv::Ptr<cv::SIFT> sift = cv::SIFT::create(400);
    std::vector<cv::Mat> descs;
    std::vector<int> labels;
    for (auto& catDir : fs::directory_iterator(stdDir)) {
        if (!catDir.is_directory()) continue;
        std::string cat = catDir.path().filename().string();
        for (auto& f : fs::directory_iterator(catDir.path())) {
            if (!f.is_regular_file()) continue;
            cv::Mat img = cv::imread(f.path().string(), cv::IMREAD_GRAYSCALE);
            if (img.empty()) continue;
            std::vector<cv::KeyPoint> kp; cv::Mat d;
            sift->detectAndCompute(img, cv::noArray(), kp, d);
            if (d.rows < 10) continue;
            int idx = (int)g_entries.size();
            g_entries.push_back({ cat, parseName(f.path().stem().string()) });
            descs.push_back(d);
            for (int r = 0; r < d.rows; r++) labels.push_back(idx);
        }
    }
    cv::vconcat(descs, g_trainDesc);
    g_labels = cv::Mat((int)labels.size(), 1, CV_32S, labels.data()).clone();
    std::cerr << "standards: " << g_entries.size() << "  descriptors: " << g_trainDesc.rows << "  threads: " << nThreads << "\n";

    for (auto& f : fs::recursive_directory_iterator(cropDir)) {
        if (!f.is_regular_file()) continue;
        auto ext = f.path().extension().string();
        for (auto& c : ext) c = (char)tolower(c);
        if (ext == ".jpg" || ext == ".jpeg" || ext == ".png") g_tasks.push(f.path().string());
    }
    std::cerr << "crops: " << g_tasks.size() << "\n";

    std::vector<std::thread> pool;
    for (int t = 0; t < nThreads; t++) pool.emplace_back(worker, t);
    for (auto& th : pool) th.join();

    std::ofstream out(outCsv);
    out << "裁片,类别,名称,票数,次名票数\n";
    for (auto& pr : g_results) {
        std::string cat = pr.second[0] >= 0 ? g_entries[pr.second[0]].cat : "?";
        std::string name = pr.second[0] >= 0 ? g_entries[pr.second[0]].name : "?";
        out << fs::path(pr.first).filename().string() << "," << cat << "," << name << "," << pr.second[1] << "," << pr.second[2] << "\n";
    }
    std::cerr << "done: " << g_results.size() << " -> " << outCsv << "\n";
    return 0;
}
