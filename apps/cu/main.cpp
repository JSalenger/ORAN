// SPDX-License-Identifier: Apache-2.0
#include "oran/common/version.h"

#include <iostream>

int main() {
  std::cout << "oran-cu " << oran::version() << " (CU placeholder)\n";
  return 0;
}
