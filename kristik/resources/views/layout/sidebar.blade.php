<nav class="navbar-default navbar-static-side" role="navigation">
    <div class="sidebar-collapse">
        <ul class="nav metismenu" id="side-menu">
            <li class="nav-header">
                <div class="dropdown profile-element"> 
                    <div class="d-flex">
                        {{-- <img alt="image" class="img-circle" src="{{ asset('img/profile-pic.png') }}" style="max-width: 40px"> --}}
                        <h4 style="line-height: 27px; color: #DFE4ED; margin-left: 10px"><strong class="font-bold">{{ Auth::user()->name }} {{ Auth::user()->last_name }}</strong></h4>
                    </div>
                    <span class="clear"> <span class="block m-t-xs"> 
                    </span> 
                </div>
                <div class="logo-element">
                    DW
                </div>
            </li>
            <li>
                <h5 style="color: #a7b1c2; padding: 14px 25px; margin: 0px; padding-bottom: 5px">Desain</h5>
            </li>
            @if (Auth::user()->hasRole('administrator'))
            {{-- Admin Settings --}}
            <li class="{{ request()->routeIs('admin.index') ? 'active' : '' }}">
                <a href="{{ route('admin.index') }}"><i class="las la-pencil-alt"></i> <span class="nav-label">Dashboard</span></a>
            </li>
            <li class="{{ request()->routeIs('admin.dyo') ? 'active' : '' }}">
                <a href="{{ route('admin.dyo') }}"><i class="las la-brush"></i> <span class="nav-label">Design Your Own</span></a>
            </li>

            @else
            {{-- User Settings --}}
            <li class="{{ request()->routeIs('user.index') ? 'active' : '' }}">
                <a href="{{ route('user.index') }}"><i class="las la-pencil-alt"></i> <span class="nav-label">Hasilkan Desain</span> </a>
            </li>
            <li class="{{ request()->routeIs('user.gallery') ? 'active' : '' }}">
                <a href="{{ route('user.gallery') }}"><i class="las la-square"></i> <span class="nav-label">Motif Saya</span></a>
            </li>
            <li class="{{ request()->routeIs('user.layouts') ? 'active' : '' }}">
                <a href="{{ route('user.layouts') }}"><i class="las la-puzzle-piece"></i> <span class="nav-label">Kain Saya</span></a>
            </li>
            
            @endif
            <li>
                <h5 style="color: #a7b1c2; padding: 14px 25px; margin: 0px; padding-bottom: 5px">Akun</h5>
            </li>
            <li class="{{ request()->routeIs('user.settings') ? 'active' : '' }}">
                <a href="{{ Auth::user()->hasRole('user') ? route('user.settings') : route('admin.settings') }}"><i class="las la-cogs"></i> <span class="nav-label">Pengaturan</span></a>
            </li>
            <li>
                <a href="{{ route('logout') }}"
                    onclick="event.preventDefault();
                    document.getElementById('logout-form').submit();">
                    <i class="las la-sign-out-alt"></i> Keluar
                </a>
                <form id="logout-form" action="{{ route('logout') }}" method="POST" style="display: none;">
                @csrf
                </form>
            </li>
        </ul>

    </div>
</nav>