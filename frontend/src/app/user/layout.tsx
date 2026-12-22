import type { ReactNode } from "react";
import { UserChartWorkspace } from "@/components/user/UserChartWorkspace";
import en from "@/i18n/en.json";
import ne from "@/i18n/ne.json";
import "./workspace.css";
import "@/components/user/calendar.css";
import "@/components/user/milan-workspace.css";

export default function UserLayout({ children }: { children: ReactNode }) {
  return (
    <>
      <UserChartWorkspace
        messagesByLocale={{ en: en.userWorkspace, ne: ne.userWorkspace }}
        chatMessagesByLocale={{ en: en.groundedChat, ne: ne.groundedChat }}
        reviewMessagesByLocale={{ en: en.userReviews, ne: ne.userReviews }}
        reviewCommonByLocale={{ en: en.reviewCommon, ne: ne.reviewCommon }}
      />
      {children}
    </>
  );
}
