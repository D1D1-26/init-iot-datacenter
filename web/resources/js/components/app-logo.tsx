import AppLogoIcon from './app-logo-icon';

export default function AppLogo() {
    return (
        <>
            <div className="bg-sidebar-primary text-sidebar-primary-foreground flex aspect-square size-8 items-center justify-center rounded-md">
                <AppLogoIcon className="size-6 fill-current" />
            </div>
            <div className="ml-1 grid flex-1 text-left leading-tight">
                <span className="font-display text-xl leading-none font-semibold text-white">INIT</span>
                <span className="truncate text-xs">Pemantau ruang server</span>
            </div>
        </>
    );
}
