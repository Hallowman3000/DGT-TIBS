// Test the exact arithmetic in Tib.mqh without a terminal or broker.
#include <algorithm>
#include <cmath>
#include <iomanip>
#include <iostream>

#define MathIsValidNumber std::isfinite
#define MathAbs std::abs
#define MathFloor std::floor
#define MathMax std::max
#define MathMin std::min
#define MathCeil std::ceil
#include "../MQL5/Experts/DGT/Tib.mqh"

int main() {
    Tib b;
    b.Init(50,500,14,100);
    long long ms;
    int seq;
    double bid, ask;
    std::cout << std::setprecision(17);
    while (std::cin >> ms >> seq >> bid >> ask) {
        if (b.Push(bid, ask))
            std::cout << ms << ',' << seq << ',' << b.open << ',' << b.high << ','
                      << b.low << ',' << b.close << ',' << b.count << ',' << b.imbalance
                      << ',' << b.threshold << ',' << b.atr_short << ',' << b.atr_long
                      << ',' << b.flow << '\n';
    }
    return std::cin.eof() ? 0 : 1;
}
