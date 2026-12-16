import { NavMain } from '@/components/nav-main';
import { NavUser } from '@/components/nav-user';
import { Sidebar, SidebarContent, SidebarFooter, SidebarHeader, SidebarMenu, SidebarMenuButton, SidebarMenuItem } from '@/components/ui/sidebar';
import { type NavItem, type SharedData } from '@/types';
import { Link, usePage } from '@inertiajs/react';
import { ChartLine, Cpu, LayoutGrid, ShieldCheck, Siren, SlidersHorizontal } from 'lucide-react';
import AppLogo from './app-logo';

const NAV: (NavItem & { adminOnly?: boolean })[] = [
    { title: 'Ringkasan', url: '/dashboard', icon: LayoutGrid },
    { title: 'Telemetri', url: '/telemetri', icon: ChartLine },
    { title: 'Insiden', url: '/insiden', icon: Siren },
    { title: 'Node', url: '/node', icon: Cpu, adminOnly: true },
    { title: 'Simulator', url: '/simulator', icon: SlidersHorizontal, adminOnly: true },
    { title: 'Keamanan', url: '/keamanan', icon: ShieldCheck, adminOnly: true },
];

export function AppSidebar() {
    const isAdmin = usePage<SharedData>().props.auth.user.role === 'admin';
    return (
        <Sidebar collapsible="icon" variant="inset">
            <SidebarHeader>
                <SidebarMenu>
                    <SidebarMenuItem>
                        <SidebarMenuButton size="lg" asChild>
                            <Link href="/dashboard" prefetch>
                                <AppLogo />
                            </Link>
                        </SidebarMenuButton>
                    </SidebarMenuItem>
                </SidebarMenu>
            </SidebarHeader>

            <SidebarContent>
                <NavMain items={NAV.filter((item) => isAdmin || !item.adminOnly)} />
            </SidebarContent>

            <SidebarFooter>
                <NavUser />
            </SidebarFooter>
        </Sidebar>
    );
}
