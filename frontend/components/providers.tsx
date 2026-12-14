"use client";

import {
  QueryClient,
  QueryClientProvider,
  useQuery,
} from "@tanstack/react-query";
import type { User } from "@supabase/supabase-js";
import { createContext, useContext, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import {
  readStoredSport,
  setCurrentSport,
  SPORTS,
  type Sport,
  type SportConfig,
} from "@/lib/sport";
import { practice, supabase } from "@/lib/supabase";
import type { Week } from "@/lib/types";

type Auth = {
  user: User | null;
  loading: boolean;
  signedIn: boolean;
  signOut: () => Promise<void>;
};
type SportState = {
  sport: Sport;
  config: SportConfig;
  setSport: (sport: Sport) => void;
};
const SportContext = createContext<SportState>({
  sport: "nfl",
  config: SPORTS.nfl,
  setSport: () => {},
});
const AuthContext = createContext<Auth>({
  user: null,
  loading: true,
  signedIn: false,
  signOut: async () => {},
});

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: { staleTime: 15_000, retry: 1, refetchOnWindowFocus: true },
        },
      }),
  );
  const [user, setUser] = useState<User | null>(null);
  const userIdRef = useRef<string | undefined>(undefined);
  const [loading, setLoading] = useState(!!supabase && !practice);
  const [sport, setSportState] = useState<Sport>("nfl");
  const [sportReady, setSportReady] = useState(false);
  useEffect(() => {
    // One-time read of the saved sport after hydration (localStorage is client-only).
    const stored = readStoredSport();
    setCurrentSport(stored);
    /* eslint-disable react-hooks/set-state-in-effect */
    setSportState(stored);
    setSportReady(true);
    /* eslint-enable react-hooks/set-state-in-effect */
  }, []);
  function setSport(next: Sport) {
    if (next === sport) return;
    setCurrentSport(next);
    // Every query is per sport; drop cached data and remount the pages.
    queryClient.clear();
    setSportState(next);
  }
  useEffect(() => {
    if (!supabase || practice) return;
    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((_event, session) => {
      setUser(session?.user ?? null);
      setLoading(false);
      if (userIdRef.current !== session?.user.id) queryClient.clear();
      userIdRef.current = session?.user.id;
    });
    return () => subscription.unsubscribe();
  }, [queryClient]);
  async function signOut() {
    await supabase?.auth.signOut();
    setUser(null);
    queryClient.clear();
  }
  return (
    <QueryClientProvider client={queryClient}>
      <AuthContext.Provider
        value={{ user, loading, signedIn: practice || !!user, signOut }}
      >
        <SportContext.Provider
          value={{ sport, config: SPORTS[sport], setSport }}
        >
          {sportReady ? (
            <div key={sport} className="sport-root">
              {children}
            </div>
          ) : null}
        </SportContext.Provider>
      </AuthContext.Provider>
    </QueryClientProvider>
  );
}
export const useAuth = () => useContext(AuthContext);
export const useSport = () => useContext(SportContext);
export function useWeek() {
  const auth = useAuth();
  return useQuery({
    queryKey: ["week", auth.signedIn],
    queryFn: () => api<Week>(`/week/${auth.signedIn ? "current" : "public"}`),
    enabled: !auth.loading,
    refetchInterval: 30_000,
  });
}
