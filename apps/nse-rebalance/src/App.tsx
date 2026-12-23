import { TooltipProvider } from "@/components/ui/tooltip"
import { RebalanceApp } from "@/features/rebalance/RebalanceApp"

export default function App() {
  return (
    <TooltipProvider>
      <RebalanceApp />
    </TooltipProvider>
  )
}
