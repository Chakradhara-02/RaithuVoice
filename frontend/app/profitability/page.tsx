import { Profitability } from "@/components/profitability-page";
import { FinancialReport } from "@/components/finance-pages";

export default function ProfitAndLoss() {
  return <><FinancialReport /><div className="comparison-section"><Profitability /></div></>;
}
