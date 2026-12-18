// SPDX-License-Identifier: Apache-2.0
#include "oran/common/version.h"

#include <gtest/gtest.h>

TEST(Version, IsNotEmpty) { EXPECT_FALSE(oran::version().empty()); }
