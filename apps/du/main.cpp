// SPDX-License-Identifier: Apache-2.0
#include "oran/common/version.h"

#include <iostream>

int main() {
  std::cout << "oran-du " << oran::version() << " (DU placeholder)\n";
  return 0;
}
