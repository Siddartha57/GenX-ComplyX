import { Component, type ReactNode } from "react";
import { BrowserRouter, Link, Navigate, Route, Routes, useLocation } from "react-router-dom";
import Layout from "@/components/Layout";
import { Empty } from "@/components/ui";
import { useSession } from "@/context/session";
import ActionItems from "@/pages/ActionItems";
import AskPolicy from "@/pages/AskPolicy";
import AuditTrail from "@/pages/AuditTrail";
import CircularDetail from "@/pages/CircularDetail";
import Circulars from "@/pages/Circulars";
import Dashboard from "@/pages/Dashboard";
import Ingest from "@/pages/Ingest";
import Login from "@/pages/Login";
import Policies from "@/pages/Policies";
import Profile from "@/pages/Profile";
import ReviewQueue from "@/pages/ReviewQueue";
import Search from "@/pages/Search";
import Users from "@/pages/Users";

/** Keeps one broken screen from blanking the whole app. */
class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) { return { error }; }
  render() {
    if (this.state.error)
      return (
        <Empty icon="!" title="This screen hit an unexpected error" text={this.state.error.message}>
          <button className="secondary" onClick={() => { this.setState({ error: null }); window.location.assign("/"); }}>Back to dashboard</button>
        </Empty>
      );
    return this.props.children;
  }
}

/** Everything except the login page needs a logged-in user. */
function RequireLogin({ children }: { children: ReactNode }) {
  const { user } = useSession();
  const location = useLocation();
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  return children;
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="login" element={<ErrorBoundary><Login /></ErrorBoundary>} />
        <Route element={<RequireLogin><Layout /></RequireLogin>}>
          <Route index element={<ErrorBoundary><Dashboard /></ErrorBoundary>} />
          <Route path="ingest" element={<ErrorBoundary><Ingest /></ErrorBoundary>} />
          <Route path="circulars" element={<ErrorBoundary><Circulars /></ErrorBoundary>} />
          <Route path="circulars/:id" element={<ErrorBoundary><CircularDetail /></ErrorBoundary>} />
          <Route path="review" element={<ErrorBoundary><ReviewQueue /></ErrorBoundary>} />
          <Route path="review/:findingId" element={<ErrorBoundary><ReviewQueue /></ErrorBoundary>} />
          <Route path="actions" element={<ErrorBoundary><ActionItems /></ErrorBoundary>} />
          <Route path="policies" element={<ErrorBoundary><Policies /></ErrorBoundary>} />
          <Route path="audit" element={<ErrorBoundary><AuditTrail /></ErrorBoundary>} />
          <Route path="ask" element={<ErrorBoundary><AskPolicy /></ErrorBoundary>} />
          <Route path="search" element={<ErrorBoundary><Search /></ErrorBoundary>} />
          <Route path="users" element={<ErrorBoundary><Users /></ErrorBoundary>} />
          <Route path="profile" element={<ErrorBoundary><Profile /></ErrorBoundary>} />
          <Route path="*" element={<Empty icon="?" title="Page not found"><Link className="primary" to="/">Go to dashboard</Link></Empty>} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
