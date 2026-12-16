import { SVGAttributes } from 'react';

/** Jalur daya yang terputus lalu tersambung lagi: PLN, UPS, server. */
export default function AppLogoIcon(props: SVGAttributes<SVGElement>) {
    return (
        <svg {...props} viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg" aria-hidden>
            <path d="M2 10.75h4.2v2.5H2zM8 5h3.4v14H8zM12.8 5h3.4v14h-3.4zM18 10.75h4v2.5h-4z" />
        </svg>
    );
}
